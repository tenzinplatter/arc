#!/usr/bin/env python3
"""Drive a sandboxed arc build: CLI runs, the TUI in tmux, and the MCP server over HTTP.

Every run lives in <repo>/target/verify-arc/<run>/ with `sandbox/` (deleted by `down`)
and `evidence/` (kept). Nothing touches the real ~/.config/arc, ~/.cache/arc or notes.
"""

import argparse
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
BINARY = REPO / "target" / "debug" / "arc"
RUNS = REPO / "target" / "verify-arc"
DEFAULT_RUN = "default"
FAKE_ORIGIN = "git@github.com:example/demo.git"
REPO_KEY = "github.com/example/demo"
TUI_SIZE = ("160", "45")
TUI_READY = r"Stories │ Iterations"
TUI_LOG = Path("/tmp/arc.log")
SEED_USER = {"user_id": "00000000-0000-0000-0000-00000000beef", "user_mention_name": "verify"}


@dataclass(frozen=True)
class Run:
    root: Path

    @property
    def sandbox(self) -> Path:
        return self.root / "sandbox"

    @property
    def evidence(self) -> Path:
        return self.root / "evidence"

    @property
    def home(self) -> Path:
        return self.sandbox / "home"

    @property
    def notes(self) -> Path:
        return self.sandbox / "notes"

    @property
    def cache(self) -> Path:
        return self.sandbox / "cache"

    @property
    def workdir(self) -> Path:
        return self.sandbox / "repo"

    @property
    def config_file(self) -> Path:
        return self.home / ".config" / "arc" / "config.toml"

    @property
    def cache_file(self) -> Path:
        return self.cache / "cache.json"

    @property
    def state_file(self) -> Path:
        return self.sandbox / "state.json"

    @property
    def tmux_socket(self) -> str:
        return f"arc-verify-{self.root.name}"


def run_for(name: str) -> Run:
    return Run(RUNS / name)


def sandbox_env(run: Run, dummy: bool = False) -> dict[str, str]:
    env = {
        "PATH": os.environ["PATH"],
        "HOME": str(run.home),
        "XDG_CONFIG_HOME": str(run.home / ".config"),
        "XDG_CACHE_HOME": str(run.home / ".cache"),
        "TERM": "xterm-256color",
        "EDITOR": "true",
        "TZ": os.environ.get("TZ", "UTC"),
    }
    if dummy:
        env["DUMMY_DATA"] = "1"
    return env


def read_state(run: Run) -> dict:
    if not run.state_file.exists():
        return {}
    return json.loads(run.state_file.read_text())


def write_state(run: Run, state: dict) -> None:
    run.state_file.write_text(json.dumps(state, indent=2))


def next_evidence_path(run: Run, label: str, suffix: str) -> Path:
    run.evidence.mkdir(parents=True, exist_ok=True)
    index = len(list(run.evidence.iterdir())) + 1
    slug = re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")[:60] or "step"
    return run.evidence / f"{index:02d}-{slug}{suffix}"


def build() -> None:
    subprocess.run(["cargo", "build", "--quiet"], cwd=REPO, check=True)


def write_config(run: Run) -> None:
    run.config_file.parent.mkdir(parents=True, exist_ok=True)
    run.config_file.write_text(
        f'notes_dir = "{run.notes}"\n'
        f'cache_dir = "{run.cache}"\n'
        'api_token = "verify-arc-dummy-token"\n'
        'editor = "true"\n'
        f'repositories_directory = "{run.sandbox}"\n'
        "\n[notifier]\nkind = \"none\"\n"
    )


def init_workdir(run: Run) -> None:
    run.workdir.mkdir(parents=True, exist_ok=True)
    git = ["git", "-C", str(run.workdir)]
    subprocess.run([*git, "init", "-q", "-b", "main"], check=True)
    subprocess.run([*git, "remote", "add", "origin", FAKE_ORIGIN], check=True)
    subprocess.run(
        [*git, "-c", "user.name=verify", "-c", "user.email=verify@example.invalid",
         "commit", "-q", "--allow-empty", "-m", "init"],
        check=True,
    )


def read_cache(run: Run) -> dict:
    if run.cache_file.exists():
        return json.loads(run.cache_file.read_text())
    return {
        "current_iterations": None, "iterations": [], "iteration_stories": None, "epics": [],
        "active_story": None, "cache_dir": str(run.cache), **SEED_USER,
    }


def write_cache(run: Run, cache: dict) -> None:
    run.cache_file.write_text(json.dumps(cache, indent=2))


def seeded_story(story_id: int, name: str, description: str) -> dict:
    return {
        "branches": [], "completed": False, "comments": [], "description": description,
        "epic_id": None, "id": story_id, "iteration_id": None, "name": name,
        "app_url": f"https://app.shortcut.com/example/story/{story_id}",
    }


def create_sandbox(run: Run) -> None:
    run.notes.mkdir(parents=True)
    run.cache.mkdir(parents=True)
    write_config(run)
    write_cache(run, read_cache(run))
    init_workdir(run)
    write_state(run, {})


def cmd_up(args: argparse.Namespace) -> int:
    run = run_for(args.run)
    if run.sandbox.exists():
        sys.exit(f"sandbox already exists: {run.sandbox} (run `down --run {args.run}` first)")
    build()
    create_sandbox(run)
    run.evidence.mkdir(parents=True, exist_ok=True)
    print(f"run:      {run.root}\nsandbox:  {run.sandbox}\nevidence: {run.evidence}")
    print(f"workdir:  {run.workdir}  (origin -> {REPO_KEY})")
    return 0


def cmd_seed_story(args: argparse.Namespace) -> int:
    run = run_for(args.run)
    cache = read_cache(run)
    cache.setdefault("stories_by_id", {})[str(args.id)] = seeded_story(args.id, args.name, args.description)
    write_cache(run, cache)
    print(f"seeded sc-{args.id} {args.name!r} into {run.cache_file}")
    return 0


def newest_source_mtime() -> float:
    sources = [*REPO.glob("crates/**/*.rs"), *REPO.glob("src/**/*.rs"), *REPO.glob("**/Cargo.toml")]
    return max(p.stat().st_mtime for p in sources if "target" not in p.parts)


def check(label: str, ok: bool, detail: str = "") -> bool:
    print(f"[{'ok' if ok else 'FAIL'}] {label}{': ' + detail if detail else ''}")
    return ok


def pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


def tmux(run: Run, *argv: str, capture: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["tmux", "-L", run.tmux_socket, *argv],
        capture_output=capture, text=True, check=False,
    )


def tui_alive(run: Run) -> bool:
    pane = tmux(run, "display-message", "-p", "-t", "arc", "#{pane_dead}", capture=True)
    return pane.returncode == 0 and pane.stdout.strip() == "0"


def mcp_url(state: dict) -> str:
    return f"http://127.0.0.1:{state['mcp_port']}/mcp"


def mcp_post(url: str, body: dict) -> tuple[int, str]:
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream"},
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, response.read().decode()
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode()


def mcp_ping(state: dict) -> bool:
    try:
        status, _ = mcp_post(mcp_url(state), {"jsonrpc": "2.0", "id": 0, "method": "tools/list", "params": {}})
    except OSError:
        return False
    return status == 200


def doctor_mcp(state: dict) -> bool:
    if "mcp_pid" not in state:
        return check("mcp server", True, "not started")
    alive = pid_alive(state["mcp_pid"])
    return check("mcp server", alive and mcp_ping(state), f"pid {state['mcp_pid']} on {mcp_url(state)}")


def doctor_tui(run: Run, state: dict) -> bool:
    if not state.get("tui"):
        return check("tui", True, "not started")
    return check("tui", tui_alive(run), f"tmux -L {run.tmux_socket} session arc")


def doctor_config(run: Run) -> bool:
    probe = subprocess.run(
        [str(BINARY), "todo", "list"], env=sandbox_env(run), cwd=run.workdir,
        capture_output=True, text=True, check=False,
    )
    return check("arc reads the sandbox config", probe.returncode == 0, probe.stderr.strip())


def cmd_doctor(args: argparse.Namespace) -> int:
    run = run_for(args.run)
    results = [
        check("sandbox exists", run.sandbox.exists(), str(run.sandbox)),
        check("binary built", BINARY.exists(), str(BINARY)),
    ]
    if not all(results):
        return 1
    state = read_state(run)
    results += [
        check("binary newer than sources", BINARY.stat().st_mtime >= newest_source_mtime(),
              "rerun `cargo build`" if BINARY.stat().st_mtime < newest_source_mtime() else ""),
        check("config isolated", str(run.config_file).startswith(str(RUNS)), str(run.config_file)),
        doctor_config(run),
        doctor_tui(run, state),
        doctor_mcp(state),
    ]
    return 0 if all(results) else 1


def record_cli(run: Run, argv: list[str], cwd: Path, result: subprocess.CompletedProcess) -> Path:
    path = next_evidence_path(run, "cli " + " ".join(argv), ".txt")
    path.write_text(
        f"$ arc {' '.join(argv)}\n# cwd: {cwd}\n# exit: {result.returncode}\n"
        f"--- stdout ---\n{result.stdout}--- stderr ---\n{result.stderr}"
    )
    return path


def cmd_arc(args: argparse.Namespace) -> int:
    run = run_for(args.run)
    argv = args.argv[1:] if args.argv[:1] == ["--"] else args.argv
    cwd = Path(args.cwd) if args.cwd else run.workdir
    result = subprocess.run(
        [str(BINARY), *argv], env=sandbox_env(run), cwd=cwd,
        input=args.stdin, capture_output=True, text=True, check=False,
    )
    sys.stdout.write(result.stdout)
    sys.stderr.write(result.stderr)
    print(f"# exit {result.returncode} -> {record_cli(run, argv, cwd, result)}", file=sys.stderr)
    return result.returncode


def tui_command(run: Run, dummy: bool) -> str:
    env = " ".join(f"{k}='{v}'" for k, v in sandbox_env(run, dummy).items())
    return f"env -i {env} {BINARY}"


def wait_for_screen(run: Run, pattern: str, timeout: float) -> str:
    deadline = time.monotonic() + timeout
    screen = ""
    while time.monotonic() < deadline:
        screen = capture_pane(run)
        if re.search(pattern, screen):
            return screen
        if not tui_alive(run):
            raise RuntimeError(f"arc exited before /{pattern}/ appeared:\n{screen}")
        time.sleep(0.2)
    raise TimeoutError(f"/{pattern}/ not on screen after {timeout}s:\n{screen}")


def capture_pane(run: Run) -> str:
    return tmux(run, "capture-pane", "-p", "-t", "arc", capture=True).stdout


def cmd_tui_start(args: argparse.Namespace) -> int:
    run = run_for(args.run)
    if tui_alive(run):
        sys.exit("tui already running for this run")
    stop_tui(run)
    width, height = TUI_SIZE
    tmux(run, "new-session", "-d", "-s", "arc", "-x", width, "-y", height, "-c", str(run.workdir),
         tui_command(run, args.dummy))
    tmux(run, "set-option", "-t", "arc", "remain-on-exit", "on")
    write_state(run, {**read_state(run), "tui": True, "tui_log_offset": tui_log_size()})
    wait_for_screen(run, args.ready, args.timeout)
    print(f"tui ready (tmux -L {run.tmux_socket} attach -t arc)")
    return 0


def cmd_tui_keys(args: argparse.Namespace) -> int:
    run = run_for(args.run)
    for key in args.keys:
        tmux(run, "send-keys", "-t", "arc", *(["-l", key[2:]] if key.startswith("l:") else [key]))
        time.sleep(args.delay)
    if args.expect:
        wait_for_screen(run, args.expect, args.timeout)
    return 0


def cmd_tui_snap(args: argparse.Namespace) -> int:
    run = run_for(args.run)
    screen = capture_pane(run)
    path = next_evidence_path(run, "tui " + args.label, ".txt")
    path.write_text(screen)
    print(screen)
    print(f"# snapshot -> {path}", file=sys.stderr)
    return 0


def tui_log_size() -> int:
    return TUI_LOG.stat().st_size if TUI_LOG.exists() else 0


def save_tui_log(run: Run, state: dict) -> None:
    if "tui_log_offset" not in state or not TUI_LOG.exists():
        return
    with TUI_LOG.open("rb") as log:
        log.seek(state["tui_log_offset"])
        next_evidence_path(run, "tui debug log", ".log").write_bytes(log.read())


def stop_tui(run: Run) -> None:
    tmux(run, "kill-server", capture=True)
    save_tui_log(run, read_state(run))


def cmd_tui_stop(args: argparse.Namespace) -> int:
    run = run_for(args.run)
    stop_tui(run)
    state = {k: v for k, v in read_state(run).items() if not k.startswith("tui")}
    write_state(run, state)
    return 0


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_for_mcp(state: dict, timeout: float) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if mcp_ping(state):
            return
        time.sleep(0.2)
    raise TimeoutError(f"mcp server not answering on {mcp_url(state)}")


def cmd_mcp_start(args: argparse.Namespace) -> int:
    run = run_for(args.run)
    state = read_state(run)
    if "mcp_pid" in state and pid_alive(state["mcp_pid"]):
        sys.exit(f"mcp already running: pid {state['mcp_pid']}")
    port = free_port()
    log = open(run.sandbox / "mcp.log", "w")
    process = subprocess.Popen(
        [str(BINARY), "mcp", "--http", f"127.0.0.1:{port}"],
        env=sandbox_env(run), cwd=run.workdir, stdout=log, stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    state = {**state, "mcp_pid": process.pid, "mcp_port": port}
    write_state(run, state)
    wait_for_mcp(state, args.timeout)
    print(f"mcp ready: {mcp_url(state)} (pid {process.pid})")
    return 0


def tool_call_body(tool: str, arguments: dict) -> dict:
    return {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": arguments}}


def cmd_mcp_call(args: argparse.Namespace) -> int:
    run = run_for(args.run)
    state = read_state(run)
    body = tool_call_body(args.tool, json.loads(args.arguments))
    status, reply = mcp_post(mcp_url(state), body)
    path = next_evidence_path(run, f"mcp {args.tool}", ".json")
    path.write_text(json.dumps({"request": body, "status": status, "reply": json.loads(reply or "null")}, indent=2))
    print(reply)
    print(f"# http {status} -> {path}", file=sys.stderr)
    return 0 if status == 200 and '"isError":false' in reply.replace(" ", "") else 1


def stop_mcp(state: dict) -> None:
    pid = state.get("mcp_pid")
    if pid and pid_alive(pid):
        os.killpg(pid, signal.SIGTERM)


def cmd_mcp_stop(args: argparse.Namespace) -> int:
    run = run_for(args.run)
    state = read_state(run)
    stop_mcp(state)
    write_state(run, {k: v for k, v in state.items() if not k.startswith("mcp_")})
    return 0


def snapshot_sandbox(run: Run) -> None:
    if run.notes.exists():
        shutil.copytree(run.notes, run.evidence / "final-notes", dirs_exist_ok=True)


def cmd_down(args: argparse.Namespace) -> int:
    run = run_for(args.run)
    if not run.sandbox.exists():
        print(f"nothing to clean: {run.sandbox}")
        return 0
    stop_tui(run)
    stop_mcp(read_state(run))
    run.evidence.mkdir(parents=True, exist_ok=True)
    snapshot_sandbox(run)
    shutil.rmtree(run.sandbox)
    print(f"removed {run.sandbox}\nevidence kept in {run.evidence}")
    return 0


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description=__doc__)
    root.add_argument("--run", default=DEFAULT_RUN, help="run name; separate runs never share state")
    sub = root.add_subparsers(required=True)

    sub.add_parser("up", help="build arc and create a fresh sandbox").set_defaults(func=cmd_up)
    sub.add_parser("doctor", help="read-only health check").set_defaults(func=cmd_doctor)
    sub.add_parser("down", help="stop everything, delete the sandbox, keep evidence").set_defaults(func=cmd_down)

    seed = sub.add_parser("seed-story", help="put a story in the sandbox cache so no Shortcut call is needed")
    seed.add_argument("id", type=int)
    seed.add_argument("name")
    seed.add_argument("--description", default="Seeded by verify-arc.")
    seed.set_defaults(func=cmd_seed_story)

    arc = sub.add_parser("arc", help="run an arc CLI command in the sandbox and record it")
    arc.add_argument("--cwd", help="working directory (default: the sandbox git repo)")
    arc.add_argument("--stdin", help="text piped to stdin")
    arc.add_argument("argv", nargs=argparse.REMAINDER)
    arc.set_defaults(func=cmd_arc)

    tui = sub.add_parser("tui").add_subparsers(required=True)
    start = tui.add_parser("start", help="launch the TUI in a private tmux server")
    start.add_argument("--dummy", action="store_true", help="DUMMY_DATA=1: fake iteration, no Shortcut calls")
    start.add_argument("--ready", default=TUI_READY, help="regex that marks the TUI as drawn")
    start.add_argument("--timeout", type=float, default=15)
    start.set_defaults(func=cmd_tui_start)
    keys = tui.add_parser("keys", help="send tmux keys; prefix literal text with l:")
    keys.add_argument("keys", nargs="+")
    keys.add_argument("--expect", help="regex to wait for after sending")
    keys.add_argument("--delay", type=float, default=0.15)
    keys.add_argument("--timeout", type=float, default=5)
    keys.set_defaults(func=cmd_tui_keys)
    snap = tui.add_parser("snap", help="save the current screen as evidence")
    snap.add_argument("label")
    snap.set_defaults(func=cmd_tui_snap)
    tui.add_parser("stop").set_defaults(func=cmd_tui_stop)

    mcp = sub.add_parser("mcp").add_subparsers(required=True)
    mstart = mcp.add_parser("start", help="serve MCP over HTTP on a free loopback port")
    mstart.add_argument("--timeout", type=float, default=15)
    mstart.set_defaults(func=cmd_mcp_start)
    call = mcp.add_parser("call", help="call one MCP tool and record request + reply")
    call.add_argument("tool")
    call.add_argument("arguments", nargs="?", default="{}", help="JSON object")
    call.set_defaults(func=cmd_mcp_call)
    mcp.add_parser("stop").set_defaults(func=cmd_mcp_stop)
    return root


def main() -> int:
    args = parser().parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())

---
name: verify-arc
description: Drive the real arc binary (Rust CLI, ratatui TUI in tmux, MCP server over HTTP) in a fully isolated sandbox and capture evidence that a feature works. Use when you need to prove a change to arc's todos, story notes, hooks, MCP tools or TUI behaves correctly end to end, not just in unit tests.
---

# verify-arc

arc is one binary with three user surfaces:

- **CLI** (primary): `arc todo …`, `arc link`, `arc log`, `arc context`, `arc branch`, `arc hook …`.
- **TUI**: `arc` with no args, a ratatui app. Driven through a private tmux server.
- **MCP**: `arc mcp` (stdio) or `arc mcp --http ADDR`. Driven over HTTP with JSON-RPC.

Everything goes through one helper, `.claude/skills/verify-arc/arc_verify.py` (stdlib Python, run from the repo root). Call it as `H=.claude/skills/verify-arc/arc_verify.py`. Global options go **before** the subcommand: `$H --run NAME <subcommand> …`.

## Isolation

Each run lives in `target/verify-arc/<run>/`:

- `sandbox/`: `home/` (sandbox `HOME`, `XDG_CONFIG_HOME`, `XDG_CACHE_HOME`), `notes/`, `cache/`, `repo/` (a git repo on `main` with `origin` set to `git@github.com:example/demo.git`, so its repo key is `github.com/example/demo`), `state.json`, `mcp.log`.
- `evidence/`: numbered proof files. `down` never deletes it.

The helper runs arc with `env -i` plus only `PATH`, the sandbox `HOME`/XDG vars, `EDITOR=true`, `TERM` and `TZ` (UTC unless you have `TZ` set). It never reads the real `~/.config/arc` or notes. The config uses `api_token = "verify-arc-dummy-token"` and `[notifier] kind = "none"`, so no real Shortcut account and no desktop notifications.

Runs with different `--run` names are fully independent (own tmux socket `arc-verify-<run>`, own free loopback port for MCP). Two agents must not share one run name.

## Launch

```sh
$H --run myrun up
```

This runs `cargo build`, then creates the sandbox. It is ready when the command prints the `run:/sandbox:/evidence:/workdir:` lines. It refuses if the sandbox already exists.

`up` also writes `sandbox/cache/cache.json` with a cached Shortcut user (id `…beef`, mention name `verify`). Without it, the TUI asks Shortcut for the user with the dummy token and exits at once with `missing field \`id\``.

Story-dependent commands (`link`, `log`, `context`, `branch`, `hook session-start`) look the story up in the cache and call Shortcut only when it is missing. The dummy token cannot reach Shortcut, so seed the story first:

```sh
$H --run myrun seed-story 4242 "Verify story" [--description TEXT]
```

Canonical branches use the cached user's mention name: `verify/sc-4242/verify-story`.

To run git in the sandbox repo, use `git -C target/verify-arc/myrun/sandbox/repo …`.

## Doctor

```sh
$H --run myrun doctor
```

Read only. It checks that the sandbox exists, the binary exists and is newer than every `.rs`/`Cargo.toml` (if not, run `cargo build`), the config path is inside the sandbox, `arc todo list` exits 0 against the sandbox config, the TUI pane is alive (not exited) if the TUI was started, and the MCP pid is alive and answers `tools/list`. Exit 0 means every line is `[ok]`. Run it first whenever anything looks wrong.

## Drive

### CLI

```sh
$H --run myrun arc todo add "write docs" --description "first line"
$H --run myrun arc --cwd /some/dir -- todo list --format json
$H --run myrun arc --stdin '{"session_id":"v1","hook_event_name":"SessionStart","cwd":"<abs workdir>","source":"startup","transcript_path":"/x.jsonl"}' -- hook session-start
```

The default cwd is the sandbox repo. Put `--cwd` and `--stdin` before `--`. All args after them go to arc. Each call prints arc's stdout/stderr and writes `evidence/NN-cli-<args>.txt` with the command, cwd, exit code, stdout and stderr. The helper's exit code is arc's.

### TUI

```sh
$H --run myrun tui start            # real mode: calls Shortcut with the dummy token, shows load errors
$H --run myrun tui start --dummy    # DUMMY_DATA=1 (see Gotchas in features/tui.md)
$H --run myrun tui keys Tab Tab Tab --expect 'No todos yet|\[ \]'
$H --run myrun tui keys '?' --expect Keybindings
$H --run myrun tui keys l:hello Enter   # l: sends literal text
$H --run myrun tui snap todos-tab
$H --run myrun tui stop
```

`start` waits for the tab bar (`Stories │ Iterations`) and fails at once, printing the screen, if arc exits first. `keys --expect` fails the same way. Keys use tmux names (`Tab`, `BTab`, `Enter`, `Escape`, `Space`, `C-c`, single chars). The pane is 160x45. `snap` saves the plain-text screen to evidence. Plain text has no colour, so the selected tab is not visible in it. Use the debug log to prove which view is active: `stop` saves the part of `/tmp/arc.log` written since `start` (key events, `SwitchToView(…)`, messages, errors) as `evidence/NN-tui-debug-log.log`. To watch live: `tmux -L arc-verify-myrun attach -t arc`.

### MCP over HTTP

```sh
$H --run myrun mcp start
$H --run myrun mcp call query '{"sql":"SELECT text, repo FROM todos"}'
$H --run myrun mcp call add_todo '{"text":"via mcp","repo":"github.com/example/demo"}'
$H --run myrun mcp stop
```

`start` binds `127.0.0.1:<free port>` with no token (loopback is allowed without one) and waits until `tools/list` answers. `call` sends one stateless `tools/call`, prints the JSON reply and writes `evidence/NN-mcp-<tool>.json` with request, HTTP status and reply. It exits 1 when the status is not 200 or `isError` is true. Server output goes to `sandbox/mcp.log`.

## Evidence

Proof standards:

- Drive the real user path: the CLI command, the key presses, the MCP tool call. Do not call internal Rust functions or edit cache files to fake a result. `seed-story` is the one exception: it stands in for the Shortcut API, which is the external boundary.
- Capture the action and the resulting state. For each write, also capture the side effect: the note file on disk (`cat target/verify-arc/myrun/sandbox/notes/...`), a follow-up `todo list --format json`, or an MCP `query`.
- Prove across surfaces when the feature spans them, for example add with the CLI and read back through MCP `query` or the TUI Todos tab.
- `DUMMY_DATA=1` is not offline. It still calls Shortcut `search/stories`. See `features/tui.md`.

Evidence files are numbered in order in `target/verify-arc/<run>/evidence/`. `down` also copies the final `notes/` tree to `evidence/final-notes/`. Cite these paths in your report.

## Cleanup

```sh
$H --run myrun down
```

It kills the run's private tmux server (and saves the TUI log), sends SIGTERM to the MCP process group it started (pid from `state.json`), copies `notes/` to `evidence/final-notes/`, and deletes `sandbox/`. It never kills by process name. `evidence/` stays. Delete `target/verify-arc/<run>/` yourself when you no longer need the proof. Run `down` after every failed attempt too, then `up` again for a clean state.

## Features

See `features/README.md` for the feature map: what each feature is, how to drive it, and what end state proves it.

# Claude Code hooks

`arc hook <event>` reads a Claude Code hook JSON payload on stdin and prints context or nudges for the session. Users install them with `arc hook install`. Each event prints nothing when the payload's `cwd` does not resolve to a story or anything fails.

## Sub-features

- `hook-session-start` prints story context, recent sessions and arc workflow instructions, and records the session.
- `hook-post-bash` links branches created from a story branch, or nudges to link them.
- `hook-stop` asks once per session for a `log_session` handoff when there is unlogged work.
- `hook-session-end` appends an automatic `## Sessions` breadcrumb when work ended without a handoff.
- `hook-install` / `hook-uninstall` edit Claude Code user settings.

## How to get to it (user POV)

- Claude Code runs the hooks after `arc hook install`.
- Manually: `echo '<json>' | arc hook session-start`.

## Driving it with arc_verify.py

Preconditions:

- Fresh sandbox, `seed-story 4242 "Verify story"`, branch `feature-x` linked with `arc link 4242`.
- `W` is the absolute path of `target/verify-arc/R/sandbox/repo`.

- **Session start.** Run `$H --run R arc --stdin '{"session_id":"v1","hook_event_name":"SessionStart","cwd":"'"$W"'","source":"startup","transcript_path":"/x.jsonl"}' -- hook session-start`. Exit 0. Stdout starts with `Shortcut story sc-4242: Verify story` and contains `arc workflow for sc-4242:`.
- **No story.** Repeat with `cwd` set to the sandbox `notes` dir. Exit 0, empty stdout.
- **Post-bash.** Run `git -C "$W" checkout -q -b verify/topic`, then send a `PostToolUse` payload (`"tool_name":"Bash","tool_input":{"command":"git checkout -b verify/topic"},"tool_response":{"stdout":"","stderr":""}`) to `hook post-bash`. Stdout is hook JSON whose `additionalContext` reads `arc: linked verify/topic to sc-4242 (stacked on feature-x)`, and the story note's `branches:` gains `verify/topic`.

## Gotchas

- Hooks swallow errors and print nothing. Empty stdout alone does not prove the "no story" path; also check `/tmp/arc.log`.
- `hook install` writes the real `~/.claude/settings.json` unless `HOME` is the sandbox's. Run it only through the helper.
- `tests/hooks.rs` holds exact payload fixtures for every event. Copy them when a payload shape is in doubt.

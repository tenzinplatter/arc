# arc verification map

This directory is the maintained source for verifying arc's user-facing behavior. Read this index, then use the matching feature file as the recipe. All commands assume `H=.claude/skills/verify-arc/arc_verify.py` from the repo root.

## Baseline preconditions

- `$H --run <run> up` created a fresh sandbox for this run, and `$H --run <run> doctor` exits 0.
- The sandbox repo `target/verify-arc/<run>/sandbox/repo` is on `main` with repo key `github.com/example/demo`.
- No real Shortcut access. Story-dependent journeys first run `$H --run <run> seed-story <id> "<name>"`.
- Never drive the user's real `arc`, their `~/.config/arc`, their notes, or an MCP server or TUI that this run did not start.

## Driving conventions

- CLI: `$H --run <run> arc [--cwd DIR] [--stdin TEXT] -- <arc args>`.
- TUI: `$H --run <run> tui start|keys|snap|stop`. Wait with `--expect REGEX`, never a fixed sleep.
- MCP: `$H --run <run> mcp start|call TOOL 'JSON'|stop`.
- Note files: read them under `target/verify-arc/<run>/sandbox/notes/`.
- Use `--format json` on `todo list` and `context` for stable assertions.

## Proof and skip reporting

- Every CLI and MCP step is recorded in `target/verify-arc/<run>/evidence/` automatically. Add `tui snap` at each TUI state you claim.
- Mutation proof needs a second, read-only view: the note file on disk plus `todo list --format json` or MCP `query`.
- Record the feature ID and entry point (CLI, TUI, MCP) with each claim.
- Report an unreachable entry point with the attempted command and the unmet precondition. Do not report it as verified through another entry point.

## Feature entry contract

Each feature file has an H1 title and one paragraph, then exactly four H2s in order: `Sub-features`, `How to get to it (user POV)`, `Driving it with arc_verify.py` (starts with `Preconditions:`), `Gotchas`.

## Features

- [Todos](./todos.md): add, nest, describe, list and complete todos from the CLI, TUI and MCP.
- [Story notes](./story-notes.md): link a branch to a story, log session handoffs, print context and canonical branch names.
- [MCP over HTTP](./mcp-http.md): the notes, todos and stories tools served on `arc mcp --http`.
- [Claude Code hooks](./hooks.md): `arc hook session-start|post-bash|stop|session-end` reading hook JSON on stdin.
- [TUI](./tui.md): tabs, help panel, Todos tab and the new-todo modal.

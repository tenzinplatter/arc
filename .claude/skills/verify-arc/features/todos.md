# Todos

Todos are Markdown checkboxes in notes. A todo added inside a git repo with a hosted `origin` goes to `todos/<host>/<owner>/<repo>.md`; `--global` (or no hosted origin) puts it in `todos.md`. Users list them with stable ids, nest them, give them indented descriptions, and complete them, which ticks the checkbox in the note.

## Sub-features

- `todo-add-repo` adds a todo scoped to the cwd repo's key.
- `todo-add-global` adds a todo to the global `todos.md`.
- `todo-description` writes `--description` as indented lines under the checkbox.
- `todo-nested` adds a child under `--parent ID` in the parent's note.
- `todo-date` stores a `--date YYYY-MM-DD` due date.
- `todo-list` prints open todos as text or JSON.
- `todo-done` completes a todo by id and ticks `[x]` in the note.

## How to get to it (user POV)

- `arc todo add|list|done` in a terminal.
- The TUI Todos tab (see [tui.md](./tui.md)).
- The MCP `add_todo` and `query` tools (see [mcp-http.md](./mcp-http.md)).

## Driving it with arc_verify.py

Preconditions:

- Fresh sandbox, `doctor` exits 0. No todos exist yet.

- **Repo todo.** Run `$H --run R arc todo add "write docs" --description "first line"`. Exit 0, stdout is one UUID (call it `P`). `sandbox/notes/todos/github.com/example/demo.md` has frontmatter `repo: github.com/example/demo`, then `- [ ] write docs` and `  first line`.
- **Child.** Run `$H --run R arc todo add child --parent P`. Exit 0, new UUID `C`. The note shows `  - [ ] child` indented under `write docs`.
- **Global.** Run `$H --run R arc todo add "global one" --global --date 2026-12-31`. `sandbox/notes/todos.md` has `- [ ] global one @31-12-2026`; the repo note is unchanged.
- **List.** Run `$H --run R arc todo list --format json`. Exit 0. `repo` is `github.com/example/demo`; `todos` has `P` with `description: "first line"`, and `C` with `parent: P`.
- **Done.** Run `$H --run R arc todo done C`. Stdout `done: child`. The note line reads `  - [x] child`. `todo list` no longer shows `C`.
- **Parent and global conflict.** Run `$H --run R arc todo add x --parent P --global`. Exit 2, stderr `the argument '--parent <PARENT>' cannot be used with '--global'`.
- **Cross-surface read.** Run `$H --run R mcp start`, then `$H --run R mcp call query '{"sql":"SELECT text, completed FROM todos"}'`. The reply text includes `{"completed":0,"text":"write docs"}` and `{"completed":1,"text":"child"}`.

## Gotchas

- Text `todo list` prints all open todos. `--format json` returns the cwd repo's todos plus global ones; from a non-repo cwd (`--cwd target/verify-arc/R/sandbox/notes`) it returns only global ones with `"repo": null`.
- Due dates are stored in the note as `@DD-MM-YYYY` but passed and printed as `YYYY-MM-DD`.
- `--parent` conflicts with `--global` (clap error, exit 2).
- A repo without a hosted `origin` silently gets global todos. The sandbox repo has a fake GitHub origin for this reason.
- Ids are deterministic UUIDs derived from content, so re-adding identical text in a fresh sandbox gives the same id.

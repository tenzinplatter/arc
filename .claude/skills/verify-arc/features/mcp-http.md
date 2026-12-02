# MCP over HTTP

`arc mcp --http ADDR` serves arc's tools (notes, todos, cached stories) over stateless MCP streamable HTTP at `http://ADDR/mcp`. Agents on other machines use it with a bearer token; loopback needs none.

## Sub-features

- `mcp-tools-list` lists `query`, `get_note`, `create_note`, `append_note`, `add_todo`, `current_story`, `log_session`, `get_story`, `get_story_note`, `create_story_note`, `active_stories`.
- `mcp-query` runs read-only SQL over notes, tags, branches and todos.
- `mcp-add-todo` adds a todo by `repo` or `global: true`.
- `mcp-remote-cwd` rejects `cwd` and asks for `branch` (`current_story`) or `repo` (`add_todo`).
- `mcp-auth` requires `Authorization: Bearer <mcp_token>` off loopback.
- `mcp-host-check` rejects unexpected `Host` headers.

## How to get to it (user POV)

- `arc mcp --http 127.0.0.1:PORT` then an MCP client (Claude Code `claude mcp add --transport http …`).
- `arc mcp` over stdio (not driven by this harness).

## Driving it with arc_verify.py

Preconditions:

- Fresh sandbox. `$H --run R mcp start` printed `mcp ready: http://127.0.0.1:<port>/mcp`.

- **Query.** Run `$H --run R mcp call query '{"sql":"SELECT text FROM todos"}'`. Exit 0, reply text `[]` in a fresh sandbox.
- **Add.** Run `$H --run R mcp call add_todo '{"text":"via mcp","repo":"github.com/example/demo"}'`. Reply text `added <uuid> to todos/github.com/example/demo.md`. The file exists in `sandbox/notes/` with `- [ ] via mcp`.
- **Read back.** Repeat the query. Reply includes `via mcp`. `$H --run R arc todo list` also shows it.
- **Remote cwd rejection.** Run `$H --run R mcp call current_story '{}'`. Exit 1, `isError: true`, text asks for `branch`.
- **Story by branch.** After `seed-story 4242 …` and `arc link 4242` on `feature-x`, run `$H --run R mcp call current_story '{"branch":"feature-x"}'`. Reply names sc-4242.

## Gotchas

- The HTTP server always behaves as remote: `cwd` is rejected even on loopback.
- Auth and Host-header checks need a token in the config and a non-default request. The helper has no switch for that. Use `curl` against the printed URL and add `mcp_token = "…"` to `sandbox/home/.config/arc/config.toml` before `mcp start`.
- `add_todo` with neither `repo` nor `global` is an error by design.
- Server stdout and stderr go to `sandbox/mcp.log`.

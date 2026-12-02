# TUI

`arc` with no arguments opens a ratatui app with tabs `Stories │ Iterations │ Notes │ Todos │ Epics │ Search`. Users browse their iteration's stories, open notes, and manage todos.

## Sub-features

- `tui-tabs` switches views with `Tab`/`L` and `BTab`/`H`.
- `tui-help` toggles the Keybindings panel with `?`.
- `tui-todos` lists open todos, toggles completion with `Space`/`Enter`, deletes with `d`.
- `tui-add-todo` opens the `New Todo` modal with `n` on the Todos tab and adds the todo.
- `tui-quit` exits with `q` or `C-c`.

## How to get to it (user POV)

- Run `arc` in a terminal (needs `fd` and `fzf` on `PATH`).

## Driving it with arc_verify.py

Preconditions:

- Fresh sandbox from `up` (it caches the Shortcut user the TUI needs). For the Todos tab, add a todo with `$H --run R arc todo add "seen in tui"` first.
- `$H --run R tui start` (real mode) printed `tui ready`.

- **Help.** Run `$H --run R tui keys '?' --expect Keybindings`, then `tui snap help`. The snapshot shows `Toggle help`, `Next view`. Close with `tui keys Escape`.
- **Todos tab.** Run `$H --run R tui keys Tab Tab Tab --expect 'seen in tui'`, then `tui snap todos`. The snapshot lists `seen in tui`.
- **Add from the modal.** Run `$H --run R tui keys n --expect 'New Todo'`, then `$H --run R tui keys 'l:from tui' Enter --expect 'from tui'`. The list gains a `── Today ──` group with `☐ from tui [todos:N]`. `sandbox/notes/todos.md` gains `- [ ] from tui @<today DD-MM-YYYY>`, and `arc todo list` shows it with `(due <today>)`.
- **Proof of view.** Run `tui stop`. The saved `NN-tui-debug-log.log` contains `SwitchToView(Todos)` and the key events.

## Gotchas

- `DUMMY_DATA=1` (`tui start --dummy`) is not offline. After loading dummy stories it still calls Shortcut `search/stories` with the dummy token. That call fails and replaces the stories with an empty list, so the Stories tab shows `No stories assigned in this iteration.` Dummy mode also skips loading todos, so the Todos tab shows `No todos yet` even when todos exist. Use real mode for todos.
- Real mode calls Shortcut with the dummy token. The Stories tab stays on `Fetching iterations...` or shows fetch errors. That is expected in the sandbox; the Todos tab still works.
- Without a cached user in `cache.json`, real mode exits at once with `missing field \`id\``. `up` writes that user. If you delete `cache.json`, rerun `seed-story` to restore it.
- `n` on the Todos tab opens the modal only when the selected todo lives in a todo list. On a todo from a story or daily note, `n` opens that note in `$EDITOR` (`true` in the sandbox, so nothing visible happens).
- TUI-added todos always go to the global `todos.md` with today's date, even when the TUI runs inside a repo.
- Completed child todos are not listed in the Todos tab.
- The README's `1-4 Switch tabs` keys do not exist; number keys do nothing. Use `Tab`/`BTab`.
- Plain-text snapshots do not show which tab is selected. Prove the view with the debug log or the view's content.
- On quit the TUI rewrites the sandbox config file.
- The Shortcut cache (`cache.json`) may be written under the sandbox `home/.cache/arc/` rather than the configured `cache/` dir. Both are inside the sandbox.

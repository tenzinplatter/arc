# Story notes

Each Shortcut story has one note under `stories/<slug>.md` with a `branches:` list and a `## Sessions` section. Users link a git branch to a story, print the current branch's story context, get the canonical branch name, and log session handoffs.

## Sub-features

- `link` adds the current branch to the story note's `branches:`, creating the note.
- `link-rename` (`--rename`) renames the branch to the canonical name and updates `branches:`.
- `context` prints the story for the current branch (text or `--format json`), or nothing.
- `branch` prints `{mention_name}/sc-{id}/{slug}[-{suffix}]`.
- `log` appends a dated `### ` entry with Done/State/Next/(Questions) under `## Sessions`.
- `trunk-guard` refuses to link `main`, `master`, `develop`, `trunk` or origin's default branch.

## How to get to it (user POV)

- `arc link`, `arc context`, `arc branch`, `arc log` in a git checkout.
- MCP `current_story`, `log_session`, `create_story_note` (see [mcp-http.md](./mcp-http.md)).

## Driving it with arc_verify.py

Preconditions:

- Fresh sandbox. Run `$H --run R seed-story 4242 "Verify story"`.
- Run `git -C target/verify-arc/R/sandbox/repo checkout -q -b feature-x`.

- **Trunk guard.** Before the checkout, `$H --run R arc link 4242` on `main` exits 1 with `Error: 'main' is a trunk branch; …` and creates no note.
- **Link.** Run `$H --run R arc link 4242`. Stdout `linked feature-x to sc-4242 in stories/verify-story.md`. The note's frontmatter lists `feature-x` under `branches:`.
- **Context.** Run `$H --run R arc context`. Stdout names `sc-4242: Verify story`, `Branch: feature-x (linked in the story note's branches)`, `Canonical branch: verify/sc-4242/verify-story`.
- **Branch.** Run `$H --run R arc branch 4242 --suffix "Part Two"`. Stdout `verify/sc-4242/verify-story-part-two`.
- **Log.** Run `$H --run R arc log --done "did a thing" --state fine --next more`. Stdout `logged to stories/verify-story.md: ### <date> <time> +00:00 · feature-x`. The note has `## Sessions` with `**Done:** did a thing`.
- **Rename.** On `feature-x`, run `$H --run R arc link 4242 --rename`. Stdout `renamed feature-x to verify/sc-4242/verify-story` and `updated branches in stories/verify-story.md`. `git -C … branch --show-current` prints the new name, and `branches:` replaces `feature-x` with it.

## Gotchas

- An unseeded story id makes arc call Shortcut with the dummy token. It fails within 3s with an API error, and arc remembers the failure in `cache/story-fetch-failures.json` for 10 minutes.
- `context` prints nothing (exit 0) when no story resolves. Empty stdout is not an error.
- Times use the sandbox `TZ` (UTC by default), so the header shows `+00:00`.

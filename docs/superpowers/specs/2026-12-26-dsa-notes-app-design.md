# DSA Notes App — Design

Date: 2026-12-26
Status: draft for approval

## Intent

I solve NeetCode 150 problems in `~/Documents/Code/neetcode`, one Python file
per problem. When I come back to an old solution, I cannot quickly see what
the problem was or why my approach works. I want a terminal chat app that
reads my solved files, matches each one to its NeetCode 150 problem, pulls
the problem statement from LeetCode, and drafts a Markdown note for it.
I approve the note before it is saved. Saved notes form a tree of topics
with problems under them, open in Obsidian, show a useful graph, and sync
through my VPS `fox` so both laptops have the same notes.

## Goals

- A terminal UI (chat + note preview) like Freebuff, built with Python and
  Textual, installed on both laptops.
- Find solved files in the solutions folder and match each to a NeetCode 150
  problem. Pull the statement and examples from LeetCode only for solved ones.
- Draft a note that follows the tree structure below. Never write a note
  without my approval.
- Notes are plain Markdown with YAML frontmatter and `[[wikilinks]]`, so
  Obsidian opens them and its graph shows topics and problems.
- Notes live in a git repo on `fox`. Both laptops clone it and stay in sync.

## Non-goals

- Not a general note editor. I edit general notes in Obsidian.
- No Obsidian plugins or special syntax. No web viewer on fox.
- No LeetCode login, submission, or online judge.
- No mobile or browser UI.
- Do not modify files in the solutions folder.

## Anti-goals

- Writing or changing a note without my approval.
- Overwriting an existing note silently. If a note exists, show it and ask:
  replace, new draft, or skip.
- Putting an API key or any secret into git.
- Inventing problem details. If the match is uncertain, ask me.

## Constraints

- Python 3.12, `uv` for install and run (already used by the solutions repo).
- `ssh fox` already works from this laptop (`~/.ssh/config`, host `fox`).
- The AI model comes from an OpenAI-compatible HTTP API. Provider, base URL,
  model, and key are in local config, not in code. Default pick: OpenCode Zen
  (`base_url = https://opencode.ai/inference/openai/v1`, model
  `deepseek-v4.1-flash-free`), with an OpenCode API key the user will provide.
  The Freebuff API is a possible later swap: change `api_base_url`, `model`,
  and the key file, with no code changes.
- LeetCode statement fetching uses the public `https://leetcode.com/graphql`
  endpoint. It needs no login, can be rate limited, and can fail. The app
  caches each fetched problem locally so a later run does not need the network.
- Obsidian vaults are folders. The notes repo folder `~/dsa-notes` is opened
  as a vault in Obsidian. Do not touch `~/vault` (that is another vault).

## Approaches considered

1. **Python terminal app with Textual (picked).** One window, chat on the
   left, live note preview on the right. One install per laptop via `uv`.
   Full control over structure and approval. Fits my Python/uv setup.
2. **Wrapper around an existing coding CLI (opencode).** Less code, but it
   needs that CLI on both laptops and is hard to force the structure,
   matching rules, and approval gate. Rejected.
3. **Local web app in the browser.** Prettier, but I asked for a terminal
   app and it adds parts to install and serve. Rejected.

## Layout of the app repo

App repo: `~/Documents/Code/dsa-notes` (pushed to a bare repo on fox:
`~/dsa-notes-app.git`), so the second laptop can clone it.

```
pyproject.toml
src/dsa_notes/
  __main__.py      entry point: `uv run dsa-notes` / `dsa-notes`
  app.py           Textual app: chat pane, preview pane, key bindings
  config.py        load ~/.config/dsa-notes/config.toml and api_key file
  catalogue.py     bundled NeetCode 150 list (data/neetcode150.json)
  solutions.py     list files, run their tests, decide solved or not
  match.py         match a file to a catalogue entry (model + confirm)
  leetcode.py      fetch statement by slug via GraphQL, cache, HTML -> MD
  llm.py           OpenAI-compatible chat completion client
  notes.py         templates, build topic/problem notes, write, update index
  sync.py          git pull on start, commit + push after approve
  state.py         saved filename -> problem matches, in config folder
data/neetcode150.json  150 entries: number, title, slug, difficulty, category
docs/superpowers/specs/   this design and the plan
setup.sh           second-laptop setup: clone app + notes from fox, check uv/ssh
```

## Behaviour

### Start

1. Load config. If missing, show a short setup message naming the config file
   and the key file.
2. Run `git pull --rebase` in the notes repo (quiet; report conflicts, do not
   guess).
3. Show the split view:
   ```
   ┌───────────────────────────┬──────────────────────────┐
   │ chat                      │ note preview             │
   │ ...                       │ (nothing yet / draft)    │
   ├───────────────────────────┴──────────────────────────┤
   │ > type here, /note <file>, /help                     │
   └──────────────────────────────────────────────────────┘
   ```
   Preview is scrollable and stays visible while chatting. A key switches
   to full-screen preview and back.

### Chat

- Free text goes to the model. The model gets the chat history, the list of
  files in the solutions folder, and the current draft note (if one is open).
  It answers questions about solutions and notes.
- `/note <file>` (or "write notes for 2sum.py" in chat, which the app maps to
  the same flow) starts the note flow for that file.
- `/notes` lists notes in the repo. `/status` shows config problems, git
  state, and last sync. `/help` lists commands and keys.

### Note flow for one file

1. **Solve check.** Run the file's tests with
   `uv run --project <solutions_dir> python <file>` (cwd = solutions dir,
   60 s timeout). Look at exit code and output:
   - clear failure markers (`FAIL`, `ERROR`, `SOME TESTS FAILED`, traceback,
     nonzero exit) -> tell me the file's tests fail and ask: skip, or make a
     draft anyway marked as not solved.
   - clear pass (exit 0 and pass markers like `ALL TESTS PASSED`, `PASS`,
     or no failure markers) -> solved.
   - cannot tell (no test output, timeout) -> ask me: solved or skip.
   No LeetCode fetch happens for a skipped file.
2. **Match.** If `state.json` has a confirmed match for this file, use it.
   Else send file name, code, and tests to the model together with the
   NeetCode 150 catalogue, and ask for the best entry (number, title, slug).
   Show it: `Matched binarysearch.py -> 704. Binary Search (Easy). Confirm?`
   On no: show up to 3 other choices or accept typed number. Save the
   confirmed match in `state.json`.
3. **Pull.** Fetch the statement and examples for the slug from LeetCode
   GraphQL. Cache in `~/.cache/dsa-notes/<slug>.json`. If the fetch fails and
   there is no cache, tell me the error, and ask: retry, or draft using my
   tests as the problem description.
4. **Draft.** Send the model: catalogue entry, statement, examples, my code,
   test result, the current topic note (if it exists), and my template.
   The model returns the note body. The app fills the frontmatter itself from
   the catalogue (so those fields are never guessed by the model).
5. **Preview and approve.** The draft appears in the preview pane, marked
   `DRAFT — not saved`. Keys:
   - `a` approve: save, update index, commit, push.
   - `e` edit: open the draft in `$EDITOR` (nvim if unset), reload preview.
   - `r` retry: ask the model again for a new draft.
   - `s` skip: discard the draft.
   Nothing touches the notes repo before `a`.
6. **Save.** If the note file already exists, show it and ask: replace, keep
   old and start a new draft, or skip. On replace/approve: write the file,
   update the topic note's problem list and `NeetCode 150.md` checkboxes,
   then `git add`, `git commit -m "notes: <Title>"`, `git push`. If push
   fails, report it (local commit stays; next start pulls --rebase first).

### Notes tree and templates

One folder per NeetCode 150 category, named as in the catalogue. Each topic
note sits at the repo root with the category name, beside the folder. This
avoids a name clash: category "Binary Search" and problem "704. Binary Search"
would otherwise both be `Binary Search/Binary Search.md`.

```
NeetCode 150.md                     index
Arrays & Hashing.md                 topic note
Arrays & Hashing/
  Two Sum.md                        problem note
Binary Search.md                    topic note
Binary Search/
  Binary Search.md                  problem note
```

- Topic note (written once, from the model, approved like any note):
  frontmatter `type: topic`, `tags: [dsa/neetcode150]`; short explanation of
  the topic in plain words, common patterns, pitfalls, and an auto-kept list
  `## Problems here` with `- [x] [[Two Sum]] — Easy` lines.
- Problem note:
  frontmatter `type: problem`, `problem`, `title`, `difficulty`, `category`,
  `link` (LeetCode URL), `solved: true/false`, `tags: [dsa/neetcode150, ...]`.
  Body: `## Question` (short, from LeetCode), `## My approach` (plain words,
  from my code), `## Code` (copy of my solution), `## Why it works`,
  `## Complexity`, `## What to remember`, `## Tests` (what the run showed),
  `## Links` (topic link and related-topic wikilinks the model proposes).
- Index `NeetCode 150.md`: one section per category, checkbox line per problem
  with `[[link]]`, ticked when the note exists. Kept updated by the app, not
  by the model.
- Frontmatter fields above are fixed. Wording inside the sections follows my
  template; I will correct the template after the first real draft.

### Fox setup (app makes these once; I run them)

```
# on fox
git init --bare ~/dsa-notes.git
git init --bare ~/dsa-notes-app.git

# on laptop 1
git clone fox:dsa-notes.git ~/dsa-notes        # notes vault
# app repo gets a remote fox:dsa-notes-app.git
```

Second laptop: clone both repos, copy `config.toml` and `api_key` (I copy my
key by hand, never through git), run `setup.sh`, open `~/dsa-notes` in
Obsidian.

### Config files (outside git)

`~/.config/dsa-notes/config.toml`:
```toml
notes_dir = "/home/aibel/dsa-notes"
solutions_dir = "/home/aibel/Documents/Code/neetcode"
api_base_url = "https://opencode.ai/inference/openai/v1"
model = "deepseek-v4.1-flash-free"
```
`~/.config/dsa-notes/api_key` (mode 600): just the key on one line.
`~/.config/dsa-notes/state.json`: confirmed file -> problem matches.

## What is left to the builder

- Build `data/neetcode150.json` (150 entries with category, slug, difficulty).
- Pick exact Textual widgets and key bindings (keep `a/e/r/s`).
- Pick the HTML-to-Markdown conversion for problem statements.
- Write the exact model prompts for matching and note drafting.
- Write tests for: catalogue loading, solved-check parsing, filename match
  confirmation, template/frontmatter fill, index update, approval gate (no
  write before `a`), overwrite protection.
- Make `setup.sh` and the two bare repos on fox.
- First real draft on one of my solved files, then adjust the template with
  me.

## Open item

- API key: the Freebuff API key is not available yet. Use an OpenCode API key
  instead. The app reads it from `~/.config/dsa-notes/api_key` (mode 600).
  The user gives the key after the app is built. The Freebuff API is a later
  swap: only `api_base_url`, `model`, and the key change.

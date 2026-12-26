# DSA Notes

A terminal chat app (Python + Textual) that turns your solved NeetCode 150 solution files into short Obsidian study notes. You approve every note before it is saved. Notes sync between laptops through the VPS named `fox`.

- Left side: chat and app log.
- Right side: live Markdown preview of the draft note.
- Notes live in `~/dsa-notes`, a git repo that syncs to `fox`.

## What it does

1. Reads a solution file from your solutions folder (for example `~/Documents/Code/neetcode/2sum.py`). It never changes those files.
2. Runs the file's inline tests.
3. Matches the file to a NeetCode 150 problem.
4. Fetches the LeetCode statement (cached in `~/.cache/dsa-notes`).
5. Drafts a problem note with these sections: Topic, Question, Example, My approach, Why it works, Complexity, Code, What to remember.
6. Shows the draft. You approve, edit, retry, or skip it.
7. On approve, writes the note, updates the topic note and `NeetCode 150.md`, then commits and pushes the vault to `fox`.

If the topic note (for example `Arrays & Hashing.md`) does not exist yet, the app drafts it next for your approval. A `Overall.md` file at the vault root holds general tips that are not tied to one problem.

## Requirements

- Python 3.12 or newer, and `uv` (https://docs.astral.sh/uv/)
- `git` and `ssh`
- Obsidian (optional, to read the notes): https://obsidian.md
- An SSH config entry for host `fox` on the new laptop
- An API key for an OpenAI-compatible model provider (Gemini is used below)
- Your solution folder, one `.py` file per problem with tests inline

## Setup on a new laptop (macOS or Linux)

### 1. Install tools

macOS:

```bash
brew install uv git
```

Linux: install `uv` from https://docs.astral.sh/uv/ and make sure `git` and `ssh` are present.

### 2. Set up SSH to `fox`

The notes vault syncs through the remote host named `fox`. Ask for the connection details, or copy the `Host fox` block from the old laptop's `~/.ssh/config`. It looks like this (use the real host address and key path):

```
Host fox
  HostName <tailscale-address-of-fox>
  User aibel
  IdentityFile ~/.ssh/<your-key>
  IdentitiesOnly yes
```

Make sure the key works:

```bash
ssh fox true
```

### 3. Clone the app

```bash
git clone https://github.com/aibelbin/DSA-note-helper.git dsa-notes-app
cd dsa-notes-app
./setup.sh
```

`setup.sh` does these steps for you:

- Checks `uv`, `git`, `ssh`, and `ssh fox`.
- Clones the notes vault from `fox:dsa-notes.git` into `~/dsa-notes` (if it is missing).
- Writes `~/.config/dsa-notes/config.toml` (if it is missing).
- Runs `uv sync`.

To use another folder for the notes or solutions, set `NOTES_DIR` or `SOLUTIONS_DIR` before running `./setup.sh`.

### 4. Set your model config and API key

Edit `~/.config/dsa-notes/config.toml`:

```toml
notes_dir = "/Users/<you>/dsa-notes"
solutions_dir = "/Users/<you>/Documents/Code/neetcode"
api_base_url = "https://generativelanguage.googleapis.com/v1beta/openai"
model = "gemini-3.5-flash"
fallback_models = ["gemini-flash-lite-latest", "gemini-3.1-flash-lite"]
```

The provider is config only. Any OpenAI-compatible endpoint works: change `api_base_url` and `model`, no code change.

`fallback_models` is optional. If the main model is busy or fails with a temporary error (HTTP 429, 500, 503, timeout), the app logs it and tries the next model in the list right away, in order. If the main model returns a bad key or a bad request, it does not fall back.

Put your API key (one line, no extra text) in `~/.config/dsa-notes/api_key`:

```bash
mkdir -p ~/.config/dsa-notes
chmod 700 ~/.config/dsa-notes
printf '%s\n' 'YOUR_API_KEY' > ~/.config/dsa-notes/api_key
chmod 600 ~/.config/dsa-notes/api_key
```

The key stays on the machine and is not committed. Do not share it.

### 5. Put your solution files in place

Copy your solutions into the folder from `solutions_dir` (default `~/Documents/Code/neetcode`), or change `solutions_dir` to where they are. Each file should run its own tests when run with `uv run --project <solutions_dir> python <file>`.

### 6. Start the app

```bash
cd ~/dsa-notes-app
uv run dsa-notes
```

### 7. Open the notes in Obsidian

Install Obsidian, open it, and choose **Open folder as vault** -> `~/dsa-notes`.

Do not touch `~/vault`.

## Commands in the app

| Command | What it does |
| --- | --- |
| `/note <file or problem>` | Start a note. It finds the file by loose name, problem title, or problem number. Examples: `/note 2sum`, `/note two sum`, `/note 1`. If several files fit, it asks you to pick one. |
| `/batch` | Queue every solution file that has no note yet. |
| `/batch <files...>` | Queue the named files. |
| `/topic <name>` | Draft the topic note for a category, for example `/topic Arrays & Hashing`. |
| `/overall <tip>` | Add a general tip bullet to `Overall.md`. |
| `/notes` | List saved notes. |
| `/status` | Show config, key, sync, and draft state. |
| `/help` | Show help. |
| `/quit` | Quit. |

Batch mode works through the queue one file at a time. After you approve or skip a draft, the next file starts by itself. Type `skip` at a prompt to move to the next file in the queue.

## Keys

Keys work when the input box is not focused (press `Esc` to leave the input):

- `a` approve and save the draft
- `e` edit the draft in `$EDITOR`
- `r` ask the model for a new draft
- `s` skip and discard the draft
- `f` toggle full-screen preview
- `Up` / `Down`, `PageUp` / `PageDown` scroll the preview
- `i` focus the input box to type
- `Esc` return to chat keys
- `Ctrl+Q` quit

The preview also scrolls with the mouse wheel.

## Notes layout

The vault (`~/dsa-notes`) looks like this:

```
~/dsa-notes/
  NeetCode 150.md              index with auto checkboxes and [[wikilinks]]
  Overall.md                   general tips and tricks, not tied to one problem
  Arrays & Hashing.md          topic note (one per category)
  Arrays & Hashing/
    Two Sum.md                 problem note
  Binary Search.md
  Binary Search/
    Koko Eating Bananas.md
  ...
```

Frontmatter is fixed by the app. Problem notes link to their topic with `[[<Category>]]`. Topic notes list their problems under `## Problems here`.

## Sync through `fox`

The notes vault is a git repo with its remote on the host named `fox` (`fox:dsa-notes.git`). The app commits and pushes after each saved note or tip. The app repo itself lives on GitHub and is also backed up on `fox`.

On another laptop, the same `ssh fox` setup is all you need. Cloning the vault from `fox` gives you the same notes. The vault is not on GitHub.

SSH connection details for `fox` are not written in this README. Use the details from your own `~/.ssh/config`.

## Checking it works

```bash
cd ~/dsa-notes-app
uv run pytest -q
```

Should print `41 passed`.

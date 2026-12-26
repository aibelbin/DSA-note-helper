#!/usr/bin/env bash
# Set up DSA Notes on a laptop. Run from the app repo: ./setup.sh
set -euo pipefail

FOX_HOST="${FOX_HOST:-fox}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="${APP_DIR:-$SCRIPT_DIR}"
NOTES_DIR="${NOTES_DIR:-$HOME/dsa-notes}"
SOLUTIONS_DIR="${SOLUTIONS_DIR:-$HOME/Documents/Code/neetcode}"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/dsa-notes"

say() { printf '%s\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

command -v uv >/dev/null 2>&1 || die "uv is not installed. Install it first: https://docs.astral.sh/uv/"
command -v git >/dev/null 2>&1 || die "git is not installed."
command -v ssh >/dev/null 2>&1 || die "ssh is not installed."

say "Checking ssh to $FOX_HOST ..."
ssh -o BatchMode=yes -o ConnectTimeout=10 "$FOX_HOST" true || die "ssh $FOX_HOST does not work. Fix ~/.ssh/config for host $FOX_HOST first."

if [ ! -d "$APP_DIR/.git" ]; then
  mkdir -p "$(dirname "$APP_DIR")"
  say "Cloning app repo to $APP_DIR ..."
  git clone "$FOX_HOST:dsa-notes-app.git" "$APP_DIR"
fi

if [ ! -d "$NOTES_DIR/.git" ]; then
  if [ -d "$NOTES_DIR" ] && [ -n "$(ls -A "$NOTES_DIR" 2>/dev/null)" ]; then
    say "warning: $NOTES_DIR exists, is not empty, and is not a git repo. Not touching it."
  else
    rmdir "$NOTES_DIR" 2>/dev/null || true
    say "Cloning notes vault to $NOTES_DIR ..."
    git clone "$FOX_HOST:dsa-notes.git" "$NOTES_DIR"
  fi
fi

mkdir -p "$CONFIG_DIR"
chmod 700 "$CONFIG_DIR"
if [ ! -f "$CONFIG_DIR/config.toml" ]; then
  cat > "$CONFIG_DIR/config.toml" <<EOF
notes_dir = "$NOTES_DIR"
solutions_dir = "$SOLUTIONS_DIR"
api_base_url = "https://generativelanguage.googleapis.com/v1beta/openai"
model = "gemini-3.5-flash"
fallback_models = ["gemini-flash-lite-latest", "gemini-3.1-flash-lite"]
EOF
  chmod 600 "$CONFIG_DIR/config.toml"
  say "Wrote $CONFIG_DIR/config.toml"
fi

if [ ! -f "$CONFIG_DIR/api_key" ]; then
  say "API key: put your key (one line) in $CONFIG_DIR/api_key and run: chmod 600 $CONFIG_DIR/api_key"
else
  chmod 600 "$CONFIG_DIR/api_key" 2>/dev/null || true
fi

if [ ! -d "$SOLUTIONS_DIR" ]; then
  say "warning: solutions folder not found: $SOLUTIONS_DIR. Put your solutions there or change solutions_dir in $CONFIG_DIR/config.toml."
fi

say "Installing app with uv ..."
(cd "$APP_DIR" && uv sync)

say ""
say "Done. Start the app:"
say "  cd \"$APP_DIR\" && uv run dsa-notes"
say "Open $NOTES_DIR as a vault in Obsidian (do not touch ~/vault)."

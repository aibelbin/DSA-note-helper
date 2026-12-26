"""Load and create ~/.config/dsa-notes config files."""

from __future__ import annotations

import os
import stat
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_BASE_URL = "https://opencode.ai/inference/openai/v1"
DEFAULT_MODEL = "deepseek-v4.1-flash-free"


class ConfigError(Exception):
    """Raised when the config file is missing or invalid."""


def default_config_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME")
    if base:
        return Path(base) / "dsa-notes"
    return Path.home() / ".config" / "dsa-notes"


def default_cache_dir() -> Path:
    base = os.environ.get("XDG_CACHE_HOME")
    if base:
        return Path(base) / "dsa-notes"
    return Path.home() / ".cache" / "dsa-notes"


@dataclass
class Config:
    notes_dir: Path
    solutions_dir: Path
    api_base_url: str
    model: str
    api_key: str
    config_dir: Path
    fallback_models: list[str] = field(default_factory=list)

    @property
    def config_path(self) -> Path:
        return self.config_dir / "config.toml"

    @property
    def key_path(self) -> Path:
        return self.config_dir / "api_key"

    @property
    def state_path(self) -> Path:
        return self.config_dir / "state.json"

    @property
    def cache_dir(self) -> Path:
        return default_cache_dir()


def _render_default_config(notes_dir: Path, solutions_dir: Path) -> str:
    return (
        f'notes_dir = "{notes_dir}"\n'
        f'solutions_dir = "{solutions_dir}"\n'
        f'api_base_url = "{DEFAULT_BASE_URL}"\n'
        f'model = "{DEFAULT_MODEL}"\n'
    )


def ensure_config(
    config_dir: Path | None = None,
    notes_dir: Path | None = None,
    solutions_dir: Path | None = None,
) -> Config:
    """Create the config file with defaults if it is missing, then load it."""
    cfg_dir = config_dir or default_config_dir()
    cfg_dir.mkdir(parents=True, exist_ok=True)
    cfg_path = cfg_dir / "config.toml"
    if not cfg_path.exists():
        notes = notes_dir or Path.home() / "dsa-notes"
        sols = solutions_dir or Path.home() / "Documents" / "Code" / "neetcode"
        cfg_path.write_text(_render_default_config(notes, sols), encoding="utf-8")
        try:
            cfg_path.chmod(stat.S_IRUSR | stat.S_IWUSR)
        except OSError:
            pass
    return load_config(cfg_dir)


def load_config(config_dir: Path | None = None) -> Config:
    cfg_dir = config_dir or default_config_dir()
    cfg_path = cfg_dir / "config.toml"
    if not cfg_path.exists():
        raise ConfigError(
            f"Config file not found: {cfg_path}. "
            "Start the app once to create it, or run setup.sh."
        )
    try:
        data = tomllib.loads(cfg_path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"Config file is not valid TOML: {cfg_path}: {exc}") from exc

    for required in ("notes_dir", "solutions_dir"):
        if not data.get(required):
            raise ConfigError(f"Config file {cfg_path} is missing '{required}'.")

    key_path = cfg_dir / "api_key"
    api_key = ""
    if key_path.exists():
        api_key = key_path.read_text(encoding="utf-8").strip()

    model = str(data.get("model") or DEFAULT_MODEL)
    raw_fallbacks = data.get("fallback_models") or []
    if isinstance(raw_fallbacks, str):
        raw_fallbacks = raw_fallbacks.split(",")
    fallback_models: list[str] = []
    if isinstance(raw_fallbacks, list):
        for item in raw_fallbacks:
            name = str(item).strip()
            if name and name != model and name not in fallback_models:
                fallback_models.append(name)

    return Config(
        notes_dir=Path(str(data["notes_dir"])).expanduser(),
        solutions_dir=Path(str(data["solutions_dir"])).expanduser(),
        api_base_url=str(data.get("api_base_url") or DEFAULT_BASE_URL).rstrip("/"),
        model=model,
        api_key=api_key,
        config_dir=cfg_dir,
        fallback_models=fallback_models,
    )

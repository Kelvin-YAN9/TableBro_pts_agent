"""
Configuration loader.

Reads settings from a JSON config file, falling back to environment variables
and then to hard-coded defaults.  Config file search order:

1. ``PTS_CONFIG`` environment variable (explicit path)
2. ``pts_config.json`` in the project root (next to the ``pts_cli`` script)
3. ``~/.pts/config.json`` (per-user config)
"""
import json
import os
from pathlib import Path


def _find_config_path() -> Path | None:
    """Return the first existing config file path, or None."""
    # 1) explicit env var
    explicit = os.environ.get("PTS_CONFIG")
    if explicit and Path(explicit).exists():
        return Path(explicit)

    # 2) project root (relative to this file: pts_cli_lib/config.py)
    project_root = Path(__file__).resolve().parent.parent
    project_config = project_root / "pts_config.json"
    if project_config.exists():
        return project_config

    # 3) user home directory
    home_config = Path.home() / ".pts" / "config.json"
    if home_config.exists():
        return home_config

    return None


def _load_config() -> dict:
    """Load config and return a flat dict."""
    path = _find_config_path()
    if path:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {}


def _get(key: str, config: dict, env_var: str, default: str) -> str:
    """Resolve a config value with precedence: file > env > default."""
    if key in config:
        return config[key]
    return os.environ.get(env_var, default)


_config = _load_config()

# ---- Exported configuration values ----
PTS_API_TOKEN = _get(
    "pts_api_token", _config, "PTS_API_TOKEN", ""
)
PTS_API_BASE_URL = _get(
    "pts_api_base_url", _config, "PTS_API_BASE_URL",
    "http://api.in.chaitin.net/pts/query",
)
LLM_API_KEY = _get(
    "llm_api_key", _config, "ANTHROPIC_API_KEY", "",
)
LLM_BASE_URL = _get(
    "llm_base_url", _config, "ANTHROPIC_BASE_URL",
    "https://api.anthropic.com",
)
LLM_MODEL = _get(
    "llm_model", _config, "LLM_MODEL", "deepseek-v4-pro",
)

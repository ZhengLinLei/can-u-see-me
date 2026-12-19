"""Environment configuration: the `.env` file and per-key config overrides.

Precedence, lowest first:
    dataclass defaults < base.yaml < variant yaml < .env < real environment < --config

Any config key can be overridden with CANUSEEME__<SECTION>__<KEY>, using `__`
between levels:
    CANUSEEME__LLM__CONTEXT_SIZE=4096
    CANUSEEME__VISION__CAMERA__INDEX=1
    CANUSEEME__ROBOT__OPTIONS={base_url: "http://192.168.1.20:9000"}
Values are read as YAML (numbers, true/false, null, [lists], {maps}); text is kept
exactly as written, so " /no_think" keeps its leading space when quoted in .env.
"""

import logging
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

log = logging.getLogger(__name__)

ENV_FILE_VAR = "CANUSEEME_ENV_FILE"
OVERRIDE_PREFIX = "CANUSEEME__"
SEPARATOR = "__"


def parse_env_file(path: Path) -> dict[str, str]:
    """Reads KEY=value lines. Supports `export KEY=...`, comments, and single or double quotes."""
    values: dict[str, str] = {}
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].lstrip()
        key, sep, value = line.partition("=")
        key = key.strip()
        if not sep or not key:
            log.warning("%s:%d: ignored, expected KEY=value", path, number)
            continue
        value = value.strip()
        quote = value[:1]
        if quote in ("'", '"') and value.find(quote, 1) > 0:
            value = value[1 : value.find(quote, 1)]  # anything after the closing quote is a comment
            if quote == '"':
                value = value.replace("\\n", "\n")
        elif " #" in value:
            value = value.split(" #", 1)[0].rstrip()  # inline comment after an unquoted value
        values[key] = value
    return values


def find_env_file(root: Path | None = None) -> Path | None:
    """$CANUSEEME_ENV_FILE, else ./.env, else .env in the repo this package runs from."""
    explicit = os.environ.get(ENV_FILE_VAR)
    if explicit:
        return Path(explicit).expanduser()
    candidates = [Path.cwd() / ".env", (root or Path(__file__).resolve().parents[2]) / ".env"]
    return next((p for p in candidates if p.is_file()), None)


def load_env_file(path: Path | None = None) -> Path | None:
    """Copies the .env values into os.environ. Variables already set win, like in Docker."""
    path = path or find_env_file()
    if path is None:
        return None
    if not path.is_file():
        raise FileNotFoundError(f"env file not found: {path}")
    os.environ.setdefault(ENV_FILE_VAR, str(path.resolve()))  # later loads read the same file
    for key, value in parse_env_file(path).items():
        os.environ.setdefault(key, value)
    log.debug("loaded %s", path)
    return path


def _parse_value(raw: str) -> Any:
    try:
        value = yaml.safe_load(raw)
    except yaml.YAMLError:
        return raw
    return raw if isinstance(value, str) else value


def env_overrides(environ: Mapping[str, str] | None = None) -> dict[str, Any]:
    """CANUSEEME__A__B=value variables as a nested dict {"a": {"b": value}}."""
    environ = os.environ if environ is None else environ
    overrides: dict[str, Any] = {}
    for name in sorted(environ):
        if not name.startswith(OVERRIDE_PREFIX):
            continue
        keys = [part.lower() for part in name[len(OVERRIDE_PREFIX) :].split(SEPARATOR)]
        if not all(keys):
            raise ValueError(f"bad config variable name: {name} (use CANUSEEME__SECTION__KEY)")
        node = overrides
        for key in keys[:-1]:
            node = node.setdefault(key, {})
            if not isinstance(node, dict):
                raise ValueError(f"{name} conflicts with another CANUSEEME__ variable")
        node[keys[-1]] = _parse_value(environ[name])
    return overrides

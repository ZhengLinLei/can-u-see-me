"""The context file: free text about the robot, its home and its people (identity.context_path).

It is read again whenever it changes on disk, so it can be edited while the robot runs.
"""

import logging
from pathlib import Path

log = logging.getLogger(__name__)


class ContextFile:
    def __init__(self, path: str | None, max_chars: int = 1000):
        self.path = Path(path) if path else None
        self.max_chars = max_chars
        self._mtime: float | None = None
        self._text = ""

    def text(self) -> str:
        if self.path is None:
            return ""
        try:
            mtime = self.path.stat().st_mtime
        except OSError:
            if self._mtime != -1.0:
                log.info("no context file at %s (optional)", self.path)
            self._mtime, self._text = -1.0, ""
            return ""
        if mtime != self._mtime:
            self._mtime = mtime
            self._text = self._read()
        return self._text

    def _read(self) -> str:
        try:
            text = self.path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as error:
            log.warning("could not read context file %s: %s", self.path, error)
            return ""
        # Lines starting with "#" are notes for whoever edits the file, not for the robot.
        text = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#")).strip()
        if len(text) > self.max_chars:
            log.warning(
                "context file %s has %d characters, using the first %d (identity.context_max_chars)",
                self.path,
                len(text),
                self.max_chars,
            )
            text = text[: self.max_chars].rsplit("\n", 1)[0].strip() or text[: self.max_chars]
        log.info("loaded context %s (%d characters)", self.path, len(text))
        return text

"""Shared local storage for media and credentials."""

import os
from pathlib import Path


_override = os.environ.get("DARK_CHANNEL_STATE_DIR")
_base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_DATA_HOME")
STATE_DIR = (Path(_override).expanduser() if _override else
             (Path(_base) if _base else Path.home() / ".local" / "share") / "QuizGeografia").resolve()

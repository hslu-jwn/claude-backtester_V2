"""Resolve UI run identifiers for results, prop cards and Monte Carlo jobs."""

from __future__ import annotations

import json
import re
from pathlib import Path

from backtester.paths import RESULTS_DIR

_RUN_ID = re.compile(r"[A-Za-z0-9_.-]+")
_VARIANT_ID = re.compile(r"research~([A-Za-z0-9_.-]+)~([A-Za-z0-9_.-]+)")


def _folder(run_id: str, results_dir: Path) -> Path | None:
    """The folder a run id names (no paths outside), whether or not it exists."""
    variant = _VARIANT_ID.fullmatch(run_id or "")
    if variant:
        if {".", ".."} & set(variant.groups()):
            return None
        return Path(results_dir) / "research" / variant[1] / "variants" / variant[2]
    if not _RUN_ID.fullmatch(run_id or "") or run_id in (".", ".."):
        return None
    return Path(results_dir) / run_id


def run_folder(run_id: str, results_dir: Path = RESULTS_DIR) -> Path | None:
    """The run's folder, or None for a name that isn't a run folder (no paths outside).
    `research~<research id>~<variant id>` is a research variant's folder."""
    folder = _folder(run_id, results_dir)
    return folder if folder is not None and (folder / "summary.json").is_file() else None


def is_group_run(folder: Path) -> bool:
    """True for a group (pair) run folder: settings.json has run.mode == "group"."""
    try:
        run = json.loads((Path(folder) / "settings.json").read_text(encoding="utf-8")).get("run")
    except (OSError, ValueError, AttributeError):
        return False
    return isinstance(run, dict) and run.get("mode") == "group"


def group_folder(run_id: str, results_dir: Path = RESULTS_DIR) -> Path | None:
    """A group run's folder (they have no summary.json, so `run_folder` never returns them);
    `research~<research id>~<variant id>` names a group research variant."""
    folder = _folder(run_id, results_dir)
    return folder if folder is not None and is_group_run(folder) else None

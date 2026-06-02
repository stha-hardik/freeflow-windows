"""Logging configuration for FreeFlow.

Call configure_logging() once at startup (done in main.py).
All freeflow.* loggers then write to stderr (dev) or a rotating log file (EXE).
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path


def configure_logging(log_level: int = logging.INFO) -> None:
    """Set up root freeflow logger with console + optional file handler."""
    root = logging.getLogger("freeflow")
    if root.handlers:
        return  # already configured

    fmt = logging.Formatter("%(asctime)s %(levelname)-8s %(name)s: %(message)s")

    # Console handler (visible in dev; suppressed in --windowed EXE)
    if sys.stderr is not None:
        console = logging.StreamHandler(sys.stderr)
        console.setFormatter(fmt)
        root.addHandler(console)

    # File handler — always active, even in the windowed EXE
    try:
        import platformdirs
        log_dir = Path(platformdirs.user_data_dir("freeflow", appauthor=False))
        log_dir.mkdir(parents=True, exist_ok=True)
        log_path = log_dir / "freeflow.log"

        from logging.handlers import RotatingFileHandler
        file_handler = RotatingFileHandler(
            log_path, maxBytes=2 * 1024 * 1024, backupCount=2, encoding="utf-8"
        )
        file_handler.setFormatter(fmt)
        root.addHandler(file_handler)
    except Exception:
        pass  # if we can't create the file, console-only is fine

    root.setLevel(log_level)
    root.propagate = False

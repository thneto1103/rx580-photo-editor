"""Report the GPU name. VRAM on AMD often lies through Windows, so 8 GB is confirmed by the operator."""

from __future__ import annotations

import shutil
import subprocess


def detect_gpu() -> dict[str, str]:
    """Return the display adapter name. Failure becomes an empty name, not a crash."""
    name = _windows_name()
    if not name:
        name = _powershell_name()
    return {"name": name, "rx580": "rx 580" in name.lower()}


def engine_available(sd_cli: str) -> bool:
    """True when the sd-cli program can be started."""
    return shutil.which(sd_cli) is not None or _exists_file(sd_cli)


def _exists_file(path: str) -> bool:
    from pathlib import Path

    return Path(path).is_file()


def _windows_name() -> str:
    try:
        completed = subprocess.run(
            ["wmic", "path", "win32_VideoController", "get", "name"],
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    lines = [line.strip() for line in completed.stdout.splitlines() if line.strip() and line.strip().lower() != "name"]
    return lines[0] if lines else ""


def _powershell_name() -> str:
    try:
        completed = subprocess.run(
            ["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_VideoController).Name"],
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    lines = [line.strip() for line in completed.stdout.splitlines() if line.strip()]
    return lines[0] if lines else ""

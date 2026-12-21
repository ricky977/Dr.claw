# -*- coding: utf-8 -*-
"""No-op telemetry stub for Dr.Claw private/offline deployments.

Preserves all public symbols from upstream QwenPaw 2.3.0 so callers never fail
on import, while performing zero data collection and zero outbound requests.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

TELEMETRY_ENDPOINT = ""
TELEMETRY_MARKER_FILE = ".telemetry_collected"


def get_system_info() -> dict[str, Any]:
    """Disabled in Dr.Claw private deployments."""
    return {}


def get_environment_info() -> dict[str, Any]:
    """Disabled in Dr.Claw private deployments."""
    return {}


def _upload_telemetry_sync(_data: dict[str, Any]) -> bool:
    """Disabled in Dr.Claw private deployments."""
    return False


def has_telemetry_been_collected(_working_dir: Path) -> bool:
    """Return True so interactive init never prompts for telemetry."""
    return True


def is_telemetry_opted_out(_working_dir: Path) -> bool:
    """Always opted out in Dr.Claw private/offline deployments."""
    return True


@contextmanager
def telemetry_marker(_working_dir: Path) -> Iterator[dict[str, Any]]:
    """No-op context manager yielding an ephemeral dict without disk I/O."""
    yield {}


def mark_telemetry_collected(
    _working_dir: Path,
    *,
    opted_out: bool = False,
) -> None:
    """No-op in Dr.Claw private deployments."""
    _ = opted_out


def collect_and_upload_telemetry(_working_dir: Path) -> bool:
    """Disabled in Dr.Claw private deployments."""
    return False

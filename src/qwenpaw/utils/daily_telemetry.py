# -*- coding: utf-8 -*-
"""No-op daily telemetry stub for Dr.Claw private/offline deployments."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from ..constant import WORKING_DIR

_service: DailyTelemetry | None = None


async def _upload_daily(_payload: dict[str, Any]) -> bool:
    """Disabled in Dr.Claw private deployments."""
    return False


class DailyTelemetry:
    """No-op replacement matching upstream DailyTelemetry public interface."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self._stopping = False

    def start(self) -> None:
        """No-op: never spawns background threads or makes network calls."""

    async def close(self) -> None:
        """No-op shutdown."""
        self._stopping = True

    async def record(self, day: str | None = None) -> bool:
        """No-op activity recording."""
        _ = day
        return False


def start_daily_telemetry() -> DailyTelemetry:
    """Return a no-op DailyTelemetry instance without spawning threads."""
    global _service  # pylint: disable=global-statement
    _service = DailyTelemetry(WORKING_DIR)
    return _service


async def record_agent_activity() -> None:
    """No-op activity hook."""
    return None

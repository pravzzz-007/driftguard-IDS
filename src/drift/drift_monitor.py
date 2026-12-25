"""
Unified DriftMonitor combining ADWIN and Page-Hinkley with pre/post-drift
performance and recovery tracking.
"""

from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass
from typing import Any

from src.drift.adwin_detector import ADWINDetector
from src.drift.page_hinkley_detector import PageHinkleyDetector


@dataclass
class DriftEvent:
    event_id: int
    position: int
    timestamp: str
    detector: str
    file_name: str
    pre_drift_error_rate: float
    post_drift_error_rate: float | None = None
    recovery_samples: int | None = None


class DriftMonitor:
    """Tracks prediction error with ADWIN and Page-Hinkley and measures recovery."""

    def __init__(
        self,
        adwin_delta: float = 0.002,
        ph_threshold: float = 50.0,
        window_size: int = 500,
        recovery_error_target: float = 0.05,
        cooldown_samples: int = 500,
    ) -> None:
        self.adwin = ADWINDetector(delta=adwin_delta)
        self.page_hinkley = PageHinkleyDetector(threshold=ph_threshold)
        self.window_size = window_size
        self.recovery_error_target = recovery_error_target
        self.cooldown_samples = cooldown_samples

        self._recent_errors: deque[int] = deque(maxlen=window_size)
        self.events: list[DriftEvent] = []
        self._pending_recovery: list[DriftEvent] = []
        self._last_event_pos: dict[str, int] = {}

    @property
    def rolling_error_rate(self) -> float:
        if not self._recent_errors:
            return 0.0
        return sum(self._recent_errors) / len(self._recent_errors)

    def update(
        self,
        error: int,
        position: int,
        timestamp: str,
        file_name: str,
    ) -> list[DriftEvent]:
        """
        Feed binary error (0 or 1) to both detectors and return any newly triggered DriftEvents.
        """
        self._recent_errors.append(int(error))
        current_err = self.rolling_error_rate

        # Check recovery for any pending drift events
        still_pending: list[DriftEvent] = []
        for ev in self._pending_recovery:
            elapsed = position - ev.position
            if elapsed >= self.window_size and ev.post_drift_error_rate is None:
                ev.post_drift_error_rate = round(current_err, 5)
            if current_err <= self.recovery_error_target and elapsed >= 50:
                ev.recovery_samples = elapsed
            elif elapsed < 10_000:
                still_pending.append(ev)
            else:
                ev.recovery_samples = None
                if ev.post_drift_error_rate is None:
                    ev.post_drift_error_rate = round(current_err, 5)
        self._pending_recovery = still_pending

        triggered: list[DriftEvent] = []
        adwin_hit = self.adwin.update(error)
        ph_hit = self.page_hinkley.update(error)

        for name, hit in [("ADWIN", adwin_hit), ("Page-Hinkley", ph_hit)]:
            if not hit:
                continue
            last_pos = self._last_event_pos.get(name, -self.cooldown_samples - 1)
            if position - last_pos < self.cooldown_samples:
                continue
            self._last_event_pos[name] = position
            ev = DriftEvent(
                event_id=len(self.events) + 1,
                position=position,
                timestamp=timestamp,
                detector=name,
                file_name=file_name,
                pre_drift_error_rate=round(current_err, 5),
            )
            self.events.append(ev)
            self._pending_recovery.append(ev)
            triggered.append(ev)

        return triggered

    def to_dicts(self) -> list[dict[str, Any]]:
        """Serialize all recorded drift events."""
        return [asdict(ev) for ev in self.events]

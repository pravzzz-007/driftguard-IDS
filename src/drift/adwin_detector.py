"""ADWIN (Adaptive Windowing) drift detector wrapper using River."""

from __future__ import annotations

from river import drift


class ADWINDetector:
    """Monitors a scalar stream (e.g., prediction error) using ADWIN."""

    def __init__(self, delta: float = 0.002) -> None:
        self.delta = delta
        self._detector = drift.ADWIN(delta=delta)
        self.n_updates = 0
        self.drift_count = 0

    def update(self, value: float) -> bool:
        """Update ADWIN with a new observation; return True if drift is detected."""
        self.n_updates += 1
        self._detector.update(float(value))
        if self._detector.drift_detected:
            self.drift_count += 1
            return True
        return False

    def reset(self) -> None:
        """Reset detector state."""
        self._detector = drift.ADWIN(delta=self.delta)

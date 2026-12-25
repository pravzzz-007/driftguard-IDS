"""Page-Hinkley drift detector wrapper using River."""

from __future__ import annotations

from river import drift


class PageHinkleyDetector:
    """Monitors a scalar stream (e.g., prediction error) using Page-Hinkley."""

    def __init__(
        self,
        min_instances: int = 30,
        delta: float = 0.005,
        threshold: float = 50.0,
        alpha: float = 0.9999,
    ) -> None:
        self.min_instances = min_instances
        self.delta = delta
        self.threshold = threshold
        self.alpha = alpha
        self._detector = drift.PageHinkley(
            min_instances=min_instances,
            delta=delta,
            threshold=threshold,
            alpha=alpha,
        )
        self.n_updates = 0
        self.drift_count = 0

    def update(self, value: float) -> bool:
        """Update Page-Hinkley with a new observation; return True if drift is detected."""
        self.n_updates += 1
        self._detector.update(float(value))
        if self._detector.drift_detected:
            self.drift_count += 1
            return True
        return False

    def reset(self) -> None:
        """Reset detector state."""
        self._detector = drift.PageHinkley(
            min_instances=self.min_instances,
            delta=self.delta,
            threshold=self.threshold,
            alpha=self.alpha,
        )

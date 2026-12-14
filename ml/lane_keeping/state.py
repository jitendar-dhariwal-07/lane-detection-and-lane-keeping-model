"""Configurable demo state thresholds with hysteresis (not safety limits)."""
class LaneState:
    def __init__(self, drift_threshold=.20, breach_threshold=.65, breach_release=.55):
        if not 0 < drift_threshold < breach_release < breach_threshold:
            raise ValueError("thresholds must satisfy 0 < drift < breach_release < breach")
        self.drift = drift_threshold
        self.breach = breach_threshold
        self.release = breach_release
        self.current = "UNAVAILABLE"

    def update(self, offset):
        if offset is None:
            self.current = "UNAVAILABLE"
        elif abs(offset) >= (self.release if self.current.startswith("BREACH") else self.breach):
            self.current = "BREACH_RIGHT" if offset > 0 else "BREACH_LEFT"
        elif abs(offset) >= self.drift:
            self.current = "DRIFTING_RIGHT" if offset > 0 else "DRIFTING_LEFT"
        else:
            self.current = "MAINTAINING"
        return self.current

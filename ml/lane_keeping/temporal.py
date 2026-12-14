"""Session-local exponential smoothing that never carries stale geometry as valid."""
import math


class OffsetSmoother:
    def __init__(self, time_constant_sec=.20, reset_gap_sec=.50):
        self.tau = max(float(time_constant_sec), .001)
        self.reset_gap = float(reset_gap_sec)
        self.value = None
        self.last_time = None

    def update(self, value, timestamp_sec):
        timestamp_sec = float(timestamp_sec)
        if value is None:
            self.reset()
            return None
        value = float(value)
        if self.value is None or self.last_time is None or timestamp_sec - self.last_time > self.reset_gap:
            self.value = value
        else:
            dt = timestamp_sec - self.last_time
            if dt <= 0:
                self.value = value
            else:
                alpha = 1 - math.exp(-dt / self.tau)
                self.value += alpha * (value - self.value)
        self.last_time = timestamp_sec
        return self.value

    def reset(self):
        self.value = self.last_time = None

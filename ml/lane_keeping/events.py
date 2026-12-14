"""Consecutive lane-breach frames are grouped into one event."""
class BreachEvents:
    def __init__(self):
        self.events = []
        self.active = None

    def update(self, state, offset, frame, timestamp_sec):
        if state not in ("BREACH_LEFT", "BREACH_RIGHT") or offset is None:
            self.close()
            return
        direction = "LEFT" if state == "BREACH_LEFT" else "RIGHT"
        if self.active is None or self.active["direction"] != direction:
            self.close()
            self.active = {
                "event_id": len(self.events) + 1, "direction": direction,
                "start_frame": int(frame), "end_frame": int(frame),
                "start_sec": float(timestamp_sec), "end_sec": float(timestamp_sec),
                "duration_sec": 0.0, "peak_offset": float(offset),
            }
        else:
            self.active["end_frame"] = int(frame)
            self.active["end_sec"] = float(timestamp_sec)
            if abs(offset) > abs(self.active["peak_offset"]):
                self.active["peak_offset"] = float(offset)
            self.active["duration_sec"] = max(0.0, self.active["end_sec"] - self.active["start_sec"])

    def close(self):
        if self.active is not None:
            self.events.append(self.active)
            self.active = None

    def snapshot(self):
        return [*self.events, *([self.active] if self.active else [])]

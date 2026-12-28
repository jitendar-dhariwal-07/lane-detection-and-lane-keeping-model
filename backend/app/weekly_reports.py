"""Local weekly PDF archive, versioned by the source report content."""
from datetime import datetime, timezone
import io
import json
from pathlib import Path
from uuid import uuid4

from ml.lane_keeping.weekly_pdf import report_identity, write_weekly_pdf


class WeeklyReports:
    def __init__(self, root):
        self.root = Path(root) / "_weekly_reports"

    def list(self, zone):
        items = []
        for path in self.root.glob("*.json"):
            try:
                item = json.loads(path.read_text(encoding="utf8"))
                if item["timezone"] == zone:
                    items.append(item)
            except (ValueError, OSError, KeyError):
                continue
        return sorted(items, key=lambda x: x["generated_at"], reverse=True)

    def read(self, identity, week, zone):
        item = next((x for x in self.list(zone) if x["report_id"] == identity and x["start_date"] == week), None)
        if not item:
            return None
        path = self.root / (item["report_id"] + ".pdf")
        return path.read_bytes() if path.exists() else None

    def generate(self, report):
        identity = report_identity(report)
        existing = self.read(identity, report["start_date"], report["timezone"])
        if existing:
            return existing
        stamp = datetime.now(timezone.utc).isoformat()
        output = io.BytesIO()
        write_weekly_pdf(report, output, display_name=report.get("display_name", "Local driver"), generated_at=stamp)
        data = output.getvalue()
        if not data.startswith(b"%PDF-") or b"%%EOF" not in data[-1024:]:
            raise ValueError("Generated report is not a complete PDF")
        self.root.mkdir(parents=True, exist_ok=True)
        temporary = self.root / (uuid4().hex + ".tmp")
        temporary.write_bytes(data)
        temporary.replace(self.root / (identity + ".pdf"))
        item = {"report_id": identity, "start_date": report["start_date"], "end_date": report["end_date"],
                "timezone": report["timezone"], "generated_at": stamp}
        temporary.write_text(json.dumps(item), encoding="utf8")
        temporary.replace(self.root / (identity + ".json"))
        return data

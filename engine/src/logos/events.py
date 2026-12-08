from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from typing import Any


class EventWriter:
    """Human progress goes to stderr; machine events go to stdout as NDJSON."""

    def __init__(self, json_mode: bool = False, *, quiet: bool = False) -> None:
        self.json_mode = json_mode
        self.quiet = quiet

    def emit(self, event: str, **data: Any) -> None:
        payload = {
            "v": 1,
            "event": event,
            "at": datetime.now(UTC).replace(microsecond=0).isoformat(),
            **data,
        }
        if self.json_mode:
            sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
            sys.stdout.flush()
        elif not self.quiet:
            self._human(event, data)

    def _human(self, event: str, data: dict[str, Any]) -> None:
        if event == "job":
            print(f"job: {data.get('id')} ({data.get('stage')})", file=sys.stderr)
        elif event == "phase":
            total = data.get("total")
            done = data.get("done")
            suffix = f" {done}/{total}" if total is not None else ""
            print(f"[{data.get('phase')}]{suffix}", file=sys.stderr)
        elif event == "progress":
            print(
                f"  {data.get('label', '')}: {data.get('done', 0)}/{data.get('total', '?')}",
                file=sys.stderr,
            )
        elif event == "warning":
            print(f"warning [{data.get('code', '')}]: {data.get('message', '')}", file=sys.stderr)
        elif event == "error":
            print(f"error [{data.get('code', '')}]: {data.get('message', '')}", file=sys.stderr)
        elif event == "done":
            print(f"done: {data.get('message', '')}", file=sys.stderr)
        elif event == "info":
            print(str(data.get("message", "")), file=sys.stderr)
        else:
            print(f"{event}: {data}", file=sys.stderr)

    def warning(self, code: str, message: str, **data: Any) -> None:
        self.emit("warning", code=code, message=message, **data)

    def error(self, code: str, message: str, **data: Any) -> None:
        self.emit("error", code=code, message=message, **data)

    def info(self, message: str) -> None:
        self.emit("info", message=message)

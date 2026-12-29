"""Import ToolSmith evaluation JSONL as TraceForge spans."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .core import TraceStore

SCHEMA_VERSION = "1.0"
OPERATION = "toolsmith.evaluate_case"
ATTRIBUTE_KEYS = {
    "case_index", "schema_valid", "tool_correct", "exact_call_correct",
    "expected_tool", "predicted_tool", "error_category",
}


def load_events(source: str | Path) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    seen: set[str] = set()
    for line_number, raw in enumerate(Path(source).read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip():
            continue
        try:
            event = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON on line {line_number}") from exc
        if not isinstance(event, dict):
            raise ValueError(f"Event on line {line_number} must be an object")
        required = {"schema_version", "run_id", "event_id", "timestamp", "operation", "status", "duration_ms", "attributes"}
        if not required.issubset(event):
            raise ValueError(f"Event on line {line_number} is missing required fields")
        if event["schema_version"] != SCHEMA_VERSION:
            raise ValueError(f"Unsupported schema version on line {line_number}")
        if not all(isinstance(event[key], str) and event[key] for key in ("run_id", "event_id", "timestamp")):
            raise ValueError(f"Event identifiers and timestamp must be non-empty strings on line {line_number}")
        if event["event_id"] in seen:
            raise ValueError(f"Duplicate event_id on line {line_number}")
        if event["operation"] != OPERATION or event["status"] not in {"ok", "error"}:
            raise ValueError(f"Unsupported operation or status on line {line_number}")
        if not isinstance(event["duration_ms"], (int, float)) or event["duration_ms"] < 0:
            raise ValueError(f"duration_ms must be a non-negative number on line {line_number}")
        if not isinstance(event["attributes"], dict):
            raise ValueError(f"attributes must be an object on line {line_number}")
        seen.add(event["event_id"])
        events.append(event)
    if not events:
        raise ValueError("No ToolSmith events found")
    return events


def ingest_toolsmith_jsonl(store: TraceStore, source: str | Path) -> list[str]:
    """Import validated evaluation outcomes; original durations remain span attributes."""
    events = load_events(source)
    groups: dict[str, list[dict[str, Any]]] = {}
    for event in events:
        groups.setdefault(event["run_id"], []).append(event)

    trace_ids: list[str] = []
    for run_id, run_events in groups.items():
        trace_id, root_id = store.start("toolsmith.evaluation", trace_id=run_id)
        for event in run_events:
            safe_attributes = {
                key: value for key, value in event["attributes"].items()
                if key in ATTRIBUTE_KEYS and isinstance(value, (str, int, float, bool, type(None)))
            }
            output = {
                "source": "toolsmith-ml",
                "event_id": event["event_id"],
                "event_timestamp": event["timestamp"],
                "recorded_duration_ms": event["duration_ms"],
                "evaluation_status": event["status"],
                "attributes": safe_attributes,
            }
            _, span_id = store.start(event["operation"], trace_id=trace_id, parent_id=root_id)
            store.finish(span_id, output=output, error=ValueError() if event["status"] == "error" else None)
        store.finish(root_id, output={"source": "toolsmith-ml", "event_count": len(run_events)})
        trace_ids.append(trace_id)
    return trace_ids


def main() -> None:
    parser = argparse.ArgumentParser(description="Import ToolSmith evaluation events into TraceForge")
    parser.add_argument("--events", required=True, help="ToolSmith JSONL export")
    parser.add_argument("--db", default="traces.db", help="TraceForge SQLite database")
    args = parser.parse_args()
    store = TraceStore(args.db)
    try:
        trace_ids = ingest_toolsmith_jsonl(store, args.events)
    finally:
        store.connection.close()
    print(json.dumps({"imported_trace_ids": trace_ids}, indent=2))


if __name__ == "__main__":
    main()

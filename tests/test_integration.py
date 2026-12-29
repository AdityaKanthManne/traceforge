import json

import pytest

from traceforge.core import TraceStore
from traceforge.integration import ingest_toolsmith_jsonl, load_events


def event(event_id="evt-1", status="error"):
    return {
        "schema_version": "1.0",
        "run_id": "run-1",
        "event_id": event_id,
        "timestamp": "2026-12-28T18:00:00+00:00",
        "operation": "toolsmith.evaluate_case",
        "status": status,
        "duration_ms": 2.5,
        "attributes": {
            "case_index": 0,
            "schema_valid": True,
            "tool_correct": False,
            "exact_call_correct": False,
            "expected_tool": "search_filing",
            "predicted_tool": "get_revenue",
            "error_category": "tool_selection_mismatch",
            "unapproved_payload": "must not be persisted",
        },
    }


def write_events(path, rows):
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")


def test_ingest_preserves_run_and_sanitizes_attributes(tmp_path):
    source = tmp_path / "events.jsonl"
    write_events(source, [event()])
    store = TraceStore(tmp_path / "traces.db")
    try:
        assert ingest_toolsmith_jsonl(store, source) == ["run-1"]
        spans = store.trace("run-1")
        assert len(spans) == 2
        assert spans[1]["status"] == "error"
        output = json.loads(spans[1]["output_json"])
        assert output["recorded_duration_ms"] == 2.5
        assert output["attributes"]["error_category"] == "tool_selection_mismatch"
        assert "unapproved_payload" not in output["attributes"]
        assert store.classify("run-1")[0]["category"] == "validation"
    finally:
        store.connection.close()


def test_rejects_duplicate_event_ids(tmp_path):
    source = tmp_path / "events.jsonl"
    write_events(source, [event(), event()])
    with pytest.raises(ValueError, match="Duplicate event_id"):
        load_events(source)


def test_rejects_invalid_json_line(tmp_path):
    source = tmp_path / "events.jsonl"
    source.write_text("{bad json}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid JSON"):
        load_events(source)

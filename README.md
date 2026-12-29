# TraceForge — Agent Failure Investigator

A local-first SQLite-backed execution trace collector with context-managed spans, error-category classification, and deterministic **recorded-output** replay.

## Quick start
```bash
python -m pip install -e '.[dev]'
traceforge demo --db traces.db
traceforge trace --db traces.db --trace-id TRACE_ID
traceforge classify --db traces.db --trace-id TRACE_ID
traceforge replay --db traces.db --trace-id TRACE_ID
pytest -q
```

The demo generates an agent trace with a failing validation span. Use the emitted trace ID for subsequent commands.

## Engineering features
- Parent/child spans with trace IDs, timestamps, status and duration inputs.
- SQLite persisted trace events and indexed lookup.
- Failure classification using a transparent error-type taxonomy.
- Replay **does not reexecute tools**; it reconstructs recorded outcomes offline.
- Stores error class but not exception messages to reduce leakage risk.

## Limitations and security
This is a functional observability core, not a distributed production platform. There is no dashboard, OpenTelemetry receiver, multi-tenant authorization, or full side-effect replay yet. Callers must avoid passing sensitive data as `output`: the store currently persists that field without redaction. No diagnostic-time improvement claims are validated.

## Statistical monitoring extension

`traceforge.anomaly` provides robust median/MAD latency flags and labelled precision, recall and F1 metrics. Run `pytest -q tests/test_anomaly.py`. The zero-MAD fallback is deliberately sensitive and should be replaced with a calibrated noise floor for production telemetry.

These functions are not yet integrated with the trace collector or dashboard. **Planned next:** group traces by task/tool, learn calibrated baselines, evaluate seeded failures without leakage, capture OpenTelemetry traces, instrument multiple services, and measure debug-time benefits in controlled experiments.

## ToolSmith ML integration

ToolSmith exports redacted evaluation outcomes as versioned JSONL events. TraceForge validates the event schema, groups cases by run, and imports them as parent/child spans while retaining the original event timestamp and measured evaluation duration as attributes. TraceForge ingestion timestamps are separate because the SQLite collector records when events are imported.

In ToolSmith, generate an event file with `toolsmith-export-trace --dataset data/examples.json --predictions predictions.json --output toolsmith-events.jsonl`. In this repository, import it with `traceforge-toolsmith-import --events toolsmith-events.jsonl --db traces.db`, then inspect the emitted trace ID with `traceforge trace --db traces.db --trace-id TRACE_ID`.

The importer persists only an allowlist of evaluation metadata; it does not store prompts or argument values. An `error` span means the evaluated model output did not match the expected call, not that a live tool was executed and failed. This integration records evaluation outcomes only and does not execute tools or replay side effects.

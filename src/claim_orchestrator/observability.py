from __future__ import annotations

import json
import sys
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, TextIO

from .artifacts import append_jsonl
from .utils import iso_utc_now, redact_secrets


def new_trace_id() -> str:
    return uuid.uuid4().hex[:16]


@dataclass(slots=True)
class AuditEntry:
    trace_id: str
    row_key: str
    stage: str
    outcome: str
    timestamp_utc: str = field(default_factory=iso_utc_now)
    rule_triggered: str = ""
    provider: str = ""
    fallback_used: bool = False
    escalated: bool = False
    latency_ms: float = 0.0
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["detail"] = redact_secrets(str(data["detail"]))
        return data


class AuditTrail:
    """Append-only JSONL decision/audit trail for explainable claim runs."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._entries: list[AuditEntry] = []

    def record(
        self,
        *,
        trace_id: str,
        row_key: str,
        stage: str,
        outcome: str,
        rule_triggered: str = "",
        provider: str = "",
        fallback_used: bool = False,
        escalated: bool = False,
        latency_ms: float = 0.0,
        detail: str = "",
    ) -> AuditEntry:
        entry = AuditEntry(
            trace_id=trace_id,
            row_key=row_key,
            stage=stage,
            outcome=outcome,
            rule_triggered=rule_triggered,
            provider=provider,
            fallback_used=fallback_used,
            escalated=escalated,
            latency_ms=round(latency_ms, 2),
            detail=redact_secrets(detail),
        )
        self._entries.append(entry)
        append_jsonl(self.path, entry.to_dict())
        return entry

    @property
    def entries(self) -> list[AuditEntry]:
        return list(self._entries)


class StructuredLogger:
    """Single-line JSON logger with secret redaction and trace correlation."""

    def __init__(self, stream: TextIO | None = None, *, enabled: bool = True) -> None:
        self._stream = stream if stream is not None else sys.stderr
        self._enabled = enabled

    def emit(
        self,
        *,
        level: str = "INFO",
        event: str,
        trace_id: str = "",
        stage: str = "",
        row_key: str = "",
        provider: str = "",
        fallback_used: bool = False,
        outcome: str = "",
        latency_ms: float | None = None,
        detail: str = "",
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "timestamp_utc": iso_utc_now(),
            "level": level.upper(),
            "event": event,
            "trace_id": trace_id,
            "stage": stage,
            "row_key": row_key,
            "provider": provider,
            "fallback_used": fallback_used,
            "outcome": outcome,
        }
        if latency_ms is not None:
            payload["latency_ms"] = round(latency_ms, 2)
        if detail:
            payload["detail"] = redact_secrets(detail)
        if self._enabled:
            self._stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
            self._stream.write("\n")
            self._stream.flush()
        return payload


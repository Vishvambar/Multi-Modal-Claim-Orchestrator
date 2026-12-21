from __future__ import annotations

import csv
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from .utils import ensure_directory, slugify, stable_json


def create_run_dir(root: Path, name: str) -> Path:
    ensure_directory(root)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    base_name = f"{stamp}-{slugify(name)}"
    candidate = root / base_name
    suffix = 1
    while candidate.exists():
        candidate = root / f"{base_name}-{suffix:02d}"
        suffix += 1
    candidate.mkdir(parents=True, exist_ok=False)
    return candidate


def write_text_atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        dir=str(path.parent),
        prefix=f".{path.name}.",
        suffix=".tmp",
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def write_csv_atomic(
    path: Path, rows: Iterable[dict[str, str]], header: list[str]
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        dir=str(path.parent),
        prefix=f".{path.name}.",
        suffix=".tmp",
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=header)
            writer.writeheader()
            writer.writerows(rows)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def append_jsonl(path: Path, record: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True))
        handle.write("\n")
        handle.flush()


def write_json(path: Path, data: object) -> None:
    write_text_atomic(path, stable_json(data))


def write_jsonl(path: Path, rows: Iterable[dict[str, object]]) -> None:
    lines = [
        json.dumps(row, ensure_ascii=False, sort_keys=True) for row in rows
    ]
    write_text_atomic(path, ("\n".join(lines) + "\n") if lines else "")


def write_text(path: Path, content: str) -> None:
    write_text_atomic(path, content)


def render_run_transcript(contract_name: str, records: list[dict[str, object]]) -> str:
    lines = [f"# Run Transcript — {contract_name}", ""]
    for record in records:
        lines.append(f"## Row {record['row_number']} — {record['row_id']}")
        lines.append("")
        lines.append(f"- Query: {record['query']}")
        lines.append(f"- Status: {record['status']}")
        lines.append(f"- Product Area: {record['product_area']}")
        lines.append(f"- Request Type: {record['request_type']}")
        lines.append(f"- Top Sources: {', '.join(record['top_sources']) or 'none'}")
        reasons = record.get("reasons", [])
        if reasons:
            lines.append(f"- Escalation Reasons: {', '.join(reasons)}")
        lines.append(f"- Response: {record['response']}")
        lines.append(f"- Justification: {record['justification']}")
        lines.append("")
    return "\n".join(lines).strip() + "\n"

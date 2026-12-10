from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

QA_DIR = Path(__file__).resolve().parent
if str(QA_DIR) not in sys.path:
    sys.path.insert(0, str(QA_DIR))

from render_evidence import render_log_to_png

BRT = timezone(timedelta(hours=-3))
EVIDENCE_DIR = QA_DIR / "evidencias"
GITHUB_EVIDENCE_BASE = "https://github.com/LuizMatt/uni-code/blob/qa/entrega-2/qa/parte-b/evidencias"


def now_brt_dt() -> datetime:
    return datetime.now(BRT)


def fmt_full(dt: datetime | None = None) -> str:
    target = dt or now_brt_dt()
    return target.strftime("%d/%m/%Y %H:%M:%S BRT")


def fmt_hm(dt: datetime | None = None) -> str:
    target = dt or now_brt_dt()
    return target.strftime("%Hh%M")


def record_probe(
    session_id: str,
    probe_id: str,
    title: str,
    command_desc: str,
    output_text: str,
    note: str,
    *,
    status: str = "Observado",
    render_terminal_png: bool = True,
) -> dict[str, Any]:
    dt = now_brt_dt()
    ts_full = fmt_full(dt)
    ts_hm = fmt_hm(dt)

    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    log_path = EVIDENCE_DIR / f"{probe_id}.log"
    png_path = EVIDENCE_DIR / f"{probe_id}.png"

    header = (
        f"=== {probe_id} ({session_id}) | {ts_full} | Status: {status} ===\n"
        f"Experimento: {title}\n"
        f"Commit: 4d99ccd\n"
        + "=" * 78
        + "\n"
        f"$ {command_desc}\n\n"
    )
    log_path.write_text(header + output_text.strip() + f"\n\n=== Observação ({ts_hm}) ===\n{note}\n", encoding="utf-8")

    if render_terminal_png:
        render_log_to_png(log_path, png_path, title=f"{probe_id} · {title[:58]}", status=status)

    entry = {
        "session_id": session_id,
        "probe_id": probe_id,
        "timestamp_brt": ts_full,
        "hm": ts_hm,
        "iso": dt.isoformat(),
        "title": title,
        "note": f"{ts_hm} {note}",
        "status": status,
        "log_file": f"{probe_id}.log",
        "png_file": f"{probe_id}.png",
        "evidencia_log": f"{GITHUB_EVIDENCE_BASE}/{probe_id}.log",
        "evidencia_png": f"{GITHUB_EVIDENCE_BASE}/{probe_id}.png",
    }

    timeline_path = EVIDENCE_DIR / f"{session_id}-timeline.jsonl"
    with timeline_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")

    print(f"[{probe_id} @ {ts_hm}] {status}: {note}")
    return entry

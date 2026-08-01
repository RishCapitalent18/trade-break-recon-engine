"""End-to-end reconciliation pipeline orchestration.

Runs: ingest (+ data-quality rejects) -> reconcile -> classify -> score, and
writes an audit-ready set of artifacts to reports/:

  * breaks_report.csv   -> full exception report, ranked by severity
  * rejects_report.csv  -> records rejected at load with reasons
  * run_summary.json    -> audit log (counts, notional, DQ, timing, params)
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import pandas as pd

from .ingest import load_and_validate
from .recon import reconcile, match_stats
from .classify import classify
from .scoring import score


def run(internal_path: str = "data/internal_ledger.csv",
        custodian_path: str = "data/custodian_confirms.csv",
        report_date: str = "2026-07-31",
        out_dir: str = "reports") -> dict:
    started = datetime.now(timezone.utc)
    os.makedirs(out_dir, exist_ok=True)

    internal, rej_int = load_and_validate(internal_path, "internal_ledger")
    custodian, rej_cust = load_and_validate(custodian_path, "custodian_confirms")
    rejects = pd.concat([rej_int, rej_cust], ignore_index=True) if \
        (not rej_int.empty or not rej_cust.empty) else pd.DataFrame()

    breaks = reconcile(internal, custodian)
    breaks = classify(breaks)
    breaks = score(breaks, report_date=report_date)

    stats = match_stats(internal, custodian, breaks)

    # Persist artifacts
    breaks.to_csv(os.path.join(out_dir, "breaks_report.csv"), index=False)
    rejects.to_csv(os.path.join(out_dir, "rejects_report.csv"), index=False)

    by_type = breaks["break_type"].value_counts().to_dict() if not breaks.empty else {}
    by_severity = breaks["severity"].value_counts().to_dict() if not breaks.empty else {}
    notional_at_risk = float(breaks["notional"].abs().sum()) if not breaks.empty else 0.0

    summary = {
        "run_timestamp_utc": started.isoformat(),
        "report_date": report_date,
        "inputs": {
            "internal_path": internal_path,
            "custodian_path": custodian_path,
        },
        "data_quality": {
            "internal_rejected": int(len(rej_int)),
            "custodian_rejected": int(len(rej_cust)),
            "total_rejected": int(len(rejects)),
        },
        "reconciliation": stats,
        "breaks_by_type": by_type,
        "breaks_by_severity": by_severity,
        "notional_at_risk": round(notional_at_risk, 2),
        "critical_breaks": int((breaks["severity"] == "CRITICAL").sum()) if not breaks.empty else 0,
        "runtime_seconds": round((datetime.now(timezone.utc) - started).total_seconds(), 3),
    }
    with open(os.path.join(out_dir, "run_summary.json"), "w") as f:
        json.dump(summary, f, indent=2)

    return {"breaks": breaks, "rejects": rejects, "summary": summary,
            "internal": internal, "custodian": custodian}


if __name__ == "__main__":
    res = run()
    s = res["summary"]
    print(json.dumps(s, indent=2))

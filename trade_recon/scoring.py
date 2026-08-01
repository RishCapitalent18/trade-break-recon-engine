"""Severity scoring.

Notional-weighted severity model that ranks breaks so the desk works the ones
that carry real financial / settlement risk first. Score is 0-100 and blends:

  * break-type weight   (economic materiality of the break kind)
  * notional component  (size of the exposure)
  * aging component     (how long the break has been open vs settlement date)

Buckets: CRITICAL >= 75, HIGH >= 55, MEDIUM >= 35, else LOW.
This mirrors a risk-scoring model that ranks engagements by severity so the
highest-impact items surface first.
"""
from __future__ import annotations

import pandas as pd

TYPE_WEIGHT = {   # 0-50
    "SIDE_BREAK": 50, "UNBOOKED_TRADE": 45, "CURRENCY_BREAK": 45,
    "MISSING_CONFIRM": 38, "PRICE_BREAK": 32, "QUANTITY_BREAK": 32,
    "SETTLEDATE_BREAK": 22, "DUPLICATE_CONFIRM": 15,
}
NOTIONAL_CAP = 3_000_000.0   # notional at which the size component maxes out
AGING_CAP_DAYS = 5


def score(breaks: pd.DataFrame, report_date: str = "2026-07-31") -> pd.DataFrame:
    if breaks.empty:
        out = breaks.copy()
        out["aging_days"] = []
        out["severity_score"] = []
        out["severity"] = []
        return out

    out = breaks.copy()
    rd = pd.Timestamp(report_date)
    td = pd.to_datetime(out["trade_date"], errors="coerce")
    out["aging_days"] = (rd - td).dt.days.clip(lower=0).fillna(0).astype(int)

    type_component = out["break_type"].map(TYPE_WEIGHT).fillna(20)
    notional_component = (out["notional"].abs().clip(upper=NOTIONAL_CAP) / NOTIONAL_CAP) * 40
    aging_component = (out["aging_days"].clip(upper=AGING_CAP_DAYS) / AGING_CAP_DAYS) * 10

    out["severity_score"] = (type_component + notional_component + aging_component).round(1)
    out["severity"] = pd.cut(
        out["severity_score"],
        bins=[-1, 35, 55, 75, 1000],
        labels=["LOW", "MEDIUM", "HIGH", "CRITICAL"],
    ).astype(str)
    return out.sort_values("severity_score", ascending=False).reset_index(drop=True)

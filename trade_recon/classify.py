"""Root-cause classification.

Each detected break is mapped to a probable operational root cause and a
resolution queue / owner. This is the layer that turns a raw diff into an
actionable exception a trade-support analyst can route without triage.
"""
from __future__ import annotations

import pandas as pd

# break_type -> (probable_root_cause, resolution_queue)
ROOT_CAUSE = {
    "MISSING_CONFIRM":  ("Late / missing custodian confirmation (timing or STP failure)", "Confirmations Desk"),
    "UNBOOKED_TRADE":   ("Trade executed but not booked in-house (capture gap)",           "Trade Capture"),
    "PRICE_BREAK":      ("Stale or revalued price / manual price override",                 "Middle Office - Pricing"),
    "QUANTITY_BREAK":   ("Partial fill or allocation not reflected on one side",            "Allocations"),
    "SETTLEDATE_BREAK": ("Settlement-calendar / holiday convention mismatch",               "Settlements"),
    "SIDE_BREAK":       ("Economic-sign error (buy/sell booked incorrectly)",               "Trade Capture - URGENT"),
    "CURRENCY_BREAK":   ("Trade booked to incorrect settlement currency",                   "Static Data / SSI"),
    "DUPLICATE_CONFIRM":("Duplicate confirmation message from custodian",                   "Confirmations Desk"),
}


def classify(breaks: pd.DataFrame) -> pd.DataFrame:
    if breaks.empty:
        breaks = breaks.copy()
        breaks["root_cause"] = []
        breaks["resolution_queue"] = []
        return breaks
    out = breaks.copy()
    out["root_cause"] = out["break_type"].map(lambda b: ROOT_CAUSE.get(b, ("Unclassified", "Ops Control"))[0])
    out["resolution_queue"] = out["break_type"].map(lambda b: ROOT_CAUSE.get(b, ("Unclassified", "Ops Control"))[1])
    return out

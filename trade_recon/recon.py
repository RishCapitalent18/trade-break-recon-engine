"""Reconciliation / matching engine.

Two-way match of the internal ledger against custodian confirmations, keyed on
trade_id. Produces three populations that any trade-support desk works from:

  * matched pairs (compared field-by-field, within tolerance)
  * internal-only  -> "Missing Confirm"  (we booked it, custodian hasn't confirmed)
  * custodian-only -> "Unbooked Trade"   (custodian reports it, we never booked it)

Field comparisons use tolerances so that economically-immaterial noise (e.g.
sub-basis-point price rounding) does not raise a false break.
"""
from __future__ import annotations

import pandas as pd

PRICE_TOL = 0.0001   # 1 basis point relative price tolerance
QTY_TOL = 0.0        # quantity must match exactly


def _detect_duplicates(cust: pd.DataFrame) -> pd.DataFrame:
    dup_ids = cust["trade_id"][cust["trade_id"].duplicated(keep=False)].unique()
    return pd.DataFrame({"trade_id": dup_ids})


def reconcile(internal: pd.DataFrame, custodian: pd.DataFrame) -> pd.DataFrame:
    """Return a long-format breaks dataframe (one row per (trade_id, break_type))."""
    dups = _detect_duplicates(custodian)
    dup_ids = set(dups["trade_id"])

    # For matching, collapse custodian duplicates to first occurrence.
    cust_dedup = custodian.drop_duplicates(subset="trade_id", keep="first")

    merged = internal.merge(
        cust_dedup, on="trade_id", how="outer",
        suffixes=("_int", "_cust"), indicator=True,
    )

    breaks = []

    def add(trade_id, break_type, detail, notional, meta):
        breaks.append({
            "trade_id": trade_id,
            "break_type": break_type,
            "detail": detail,
            "notional": float(notional) if pd.notna(notional) else 0.0,
            **meta,
        })

    for _, r in merged.iterrows():
        tid = r["trade_id"]
        if r["_merge"] == "left_only":
            add(tid, "MISSING_CONFIRM",
                "Booked internally but no custodian confirmation received",
                r.get("notional_int"),
                {"counterparty": r.get("counterparty_int"), "book": r.get("book_int"),
                 "ticker": r.get("ticker_int"), "trade_date": r.get("trade_date_int")})
            continue
        if r["_merge"] == "right_only":
            add(tid, "UNBOOKED_TRADE",
                "Custodian confirmed a trade that was never booked internally",
                r.get("notional_cust"),
                {"counterparty": r.get("counterparty_cust"), "book": r.get("book_cust"),
                 "ticker": r.get("ticker_cust"), "trade_date": r.get("trade_date_cust")})
            continue

        # matched on both sides -> field-level comparison
        notional = r.get("notional_int")
        meta = {"counterparty": r.get("counterparty_int"), "book": r.get("book_int"),
                "ticker": r.get("ticker_int"), "trade_date": r.get("trade_date_int")}

        if tid in dup_ids:
            add(tid, "DUPLICATE_CONFIRM",
                "Custodian sent more than one confirmation for the same trade_id",
                notional, meta)

        if str(r["side_int"]) != str(r["side_cust"]):
            add(tid, "SIDE_BREAK",
                f"Side differs: internal={r['side_int']} custodian={r['side_cust']}",
                notional, meta)

        if str(r["currency_int"]) != str(r["currency_cust"]):
            add(tid, "CURRENCY_BREAK",
                f"Currency differs: internal={r['currency_int']} custodian={r['currency_cust']}",
                notional, meta)

        if abs(float(r["quantity_int"]) - float(r["quantity_cust"])) > QTY_TOL:
            add(tid, "QUANTITY_BREAK",
                f"Quantity differs: internal={r['quantity_int']:.0f} custodian={r['quantity_cust']:.0f}",
                notional, meta)

        pi, pc = float(r["price_int"]), float(r["price_cust"])
        if pi > 0 and abs(pi - pc) / pi > PRICE_TOL:
            add(tid, "PRICE_BREAK",
                f"Price differs: internal={pi:.4f} custodian={pc:.4f} "
                f"({(pc - pi) / pi * 1e4:+.1f} bps)",
                notional, meta)

        if str(r["settle_date_int"]) != str(r["settle_date_cust"]):
            add(tid, "SETTLEDATE_BREAK",
                f"Settlement date differs: internal={r['settle_date_int']} custodian={r['settle_date_cust']}",
                notional, meta)

    cols = ["trade_id", "break_type", "detail", "notional",
            "ticker", "counterparty", "book", "trade_date"]
    return pd.DataFrame(breaks, columns=cols)


def match_stats(internal: pd.DataFrame, custodian: pd.DataFrame, breaks: pd.DataFrame) -> dict:
    n_int = len(internal)
    broken_ids = set(breaks["trade_id"]) if not breaks.empty else set()
    matched_ids = set(internal["trade_id"]) & set(custodian["trade_id"])
    clean_matched = len(matched_ids - broken_ids)
    return {
        "internal_trades": n_int,
        "custodian_trades": len(custodian),
        "clean_matched": clean_matched,
        "match_rate": round(clean_matched / n_int * 100, 2) if n_int else 0.0,
        "total_breaks": len(breaks),
        "trades_with_breaks": len(broken_ids),
    }

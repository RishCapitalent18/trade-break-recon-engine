"""Ingest layer with data-quality validation.

Mirrors an ETL 'reject bad records at load' discipline: every incoming row is
schema-checked and business-rule-checked BEFORE it reaches reconciliation, so
the recon never stalls on malformed inputs. Rejected rows are captured with a
reason so the exception can be routed back to the source system owner.
"""
from __future__ import annotations

import pandas as pd

REQUIRED_COLUMNS = [
    "trade_id", "account_id", "ticker", "cusip", "side", "quantity",
    "price", "currency", "trade_date", "settle_date", "counterparty", "book",
]
VALID_SIDES = {"BUY", "SELL"}


def _reject(reason: str, row: pd.Series) -> dict:
    d = row.to_dict()
    d["reject_reason"] = reason
    return d


def validate(df: pd.DataFrame, source: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (clean_df, rejects_df) for a given source dataframe."""
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"{source}: missing required columns {missing}")

    clean_rows, rejects = [], []
    for _, row in df.iterrows():
        # 1) mandatory key
        if pd.isna(row["trade_id"]) or str(row["trade_id"]).strip() == "":
            rejects.append(_reject("MISSING_TRADE_ID", row)); continue
        # 2) numeric + positive quantity
        try:
            qty = float(row["quantity"])
        except (TypeError, ValueError):
            rejects.append(_reject("NON_NUMERIC_QUANTITY", row)); continue
        if qty <= 0:
            rejects.append(_reject("NON_POSITIVE_QUANTITY", row)); continue
        # 3) numeric + positive price
        try:
            px = float(row["price"])
        except (TypeError, ValueError):
            rejects.append(_reject("NON_NUMERIC_PRICE", row)); continue
        if px <= 0:
            rejects.append(_reject("NON_POSITIVE_PRICE", row)); continue
        # 4) valid side
        if str(row["side"]).upper() not in VALID_SIDES:
            rejects.append(_reject("INVALID_SIDE", row)); continue
        # 5) parseable dates
        if pd.isna(pd.to_datetime(row["trade_date"], errors="coerce")) or \
           pd.isna(pd.to_datetime(row["settle_date"], errors="coerce")):
            rejects.append(_reject("UNPARSEABLE_DATE", row)); continue
        clean_rows.append(row)

    clean = pd.DataFrame(clean_rows).reset_index(drop=True)
    if not clean.empty:
        clean["quantity"] = clean["quantity"].astype(float)
        clean["price"] = clean["price"].astype(float)
        clean["side"] = clean["side"].str.upper()
        clean["notional"] = clean["quantity"] * clean["price"]
    rej = pd.DataFrame(rejects)
    if not rej.empty:
        rej.insert(0, "source", source)
    return clean, rej


def load_and_validate(path: str, source: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    return validate(pd.read_csv(path, dtype={"trade_id": str}), source)

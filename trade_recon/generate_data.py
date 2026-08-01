"""Synthetic data generator.

Produces two end-of-day files that a trade-support / Operations team would
reconcile every morning:

  * internal_ledger.csv    -> the firm's own booking system (source of truth-ish)
  * custodian_confirms.csv -> confirmations received from the custodian / counterparty

The custodian file is intentionally seeded with realistic reconciliation breaks
(price differences, quantity differences, settlement-date mismatches, missing
confirms, unbooked trades, side/currency flips, duplicates) plus a handful of
malformed rows so the ingest layer's data-quality checks have something to reject.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

RNG = np.random.default_rng(42)

SECURITIES = [
    ("AAPL", "037833100", "USD"), ("MSFT", "594918104", "USD"),
    ("AMZN", "023135106", "USD"), ("NVDA", "67066G104", "USD"),
    ("JPM", "46625H100", "USD"),  ("XOM", "30231G102", "USD"),
    ("VOD", "92857W308", "GBP"),  ("SAP", "716460105", "EUR"),
    ("TM", "892331307", "JPY"),   ("HSBC", "404280406", "GBP"),
]
COUNTERPARTIES = ["MSSB", "GSCO", "JPMS", "BARC", "CITI", "UBSW"]
BOOKS = ["EQ-CASH-01", "EQ-CASH-02", "EQ-DERIV-01", "FI-CASH-01"]


def _business_day(base: pd.Timestamp, offset: int) -> pd.Timestamp:
    return (base + pd.tseries.offsets.BDay(offset)).normalize()


def generate(n_trades: int = 1000, trade_date: str = "2026-07-30") -> tuple[pd.DataFrame, pd.DataFrame]:
    td = pd.Timestamp(trade_date)
    rows = []
    for i in range(n_trades):
        tkr, cusip, ccy = SECURITIES[RNG.integers(len(SECURITIES))]
        side = "BUY" if RNG.random() < 0.5 else "SELL"
        qty = int(RNG.integers(1, 50)) * 100          # round lots
        price = round(float(RNG.uniform(15, 750)), 2)
        rows.append({
            "trade_id": f"T{1000000 + i}",
            "account_id": f"ACC{RNG.integers(1, 40):03d}",
            "ticker": tkr,
            "cusip": cusip,
            "side": side,
            "quantity": qty,
            "price": price,
            "currency": ccy,
            "trade_date": td.date().isoformat(),
            "settle_date": _business_day(td, 2).date().isoformat(),   # T+2
            "counterparty": COUNTERPARTIES[RNG.integers(len(COUNTERPARTIES))],
            "book": BOOKS[RNG.integers(len(BOOKS))],
        })
    internal = pd.DataFrame(rows)

    # Custodian file starts as a copy, then we inject breaks.
    cust = internal.copy(deep=True)

    def sample(frac):
        k = max(1, int(len(cust) * frac))
        return RNG.choice(cust.index, size=k, replace=False)

    # 1) Price breaks (revaluation / stale-price differences)
    for idx in sample(0.03):
        cust.loc[idx, "price"] = round(cust.loc[idx, "price"] * (1 + RNG.uniform(0.01, 0.08)), 2)

    # 2) Quantity breaks (partial fills / allocation errors) -- kept positive
    for idx in sample(0.02):
        q = int(cust.loc[idx, "quantity"])
        delta = 100 * int(RNG.integers(1, 4)) * (1 if RNG.random() < 0.5 else -1)
        cust.loc[idx, "quantity"] = max(100, q + delta)

    # 3) Settlement-date breaks (settlement-calendar / holiday mismatch)
    for idx in sample(0.02):
        cust.loc[idx, "settle_date"] = _business_day(pd.Timestamp(cust.loc[idx, "settle_date"]),
                                                      int(RNG.integers(1, 3))).date().isoformat()

    # 4) Side flips (economic-sign errors)
    for idx in sample(0.006):
        cust.loc[idx, "side"] = "SELL" if cust.loc[idx, "side"] == "BUY" else "BUY"

    # 5) Currency mismatch (booking to wrong ISO currency)
    for idx in sample(0.006):
        cust.loc[idx, "currency"] = "USD" if cust.loc[idx, "currency"] != "USD" else "EUR"

    # 6) Duplicates on the custodian side
    dup_idx = sample(0.005)
    dups = cust.loc[dup_idx].copy()
    cust = pd.concat([cust, dups], ignore_index=True)

    # 7) Missing confirms: internal has the trade, custodian does not
    drop_idx = sample(0.02)
    cust = cust.drop(index=drop_idx).reset_index(drop=True)

    # 8) Unbooked trades: custodian reports trades the firm never booked
    extra = []
    for j in range(int(n_trades * 0.01)):
        tkr, cusip, ccy = SECURITIES[RNG.integers(len(SECURITIES))]
        extra.append({
            "trade_id": f"T{9000000 + j}",
            "account_id": f"ACC{RNG.integers(1, 40):03d}",
            "ticker": tkr, "cusip": cusip,
            "side": "BUY" if RNG.random() < 0.5 else "SELL",
            "quantity": int(RNG.integers(1, 50)) * 100,
            "price": round(float(RNG.uniform(15, 750)), 2),
            "currency": ccy,
            "trade_date": td.date().isoformat(),
            "settle_date": _business_day(td, 2).date().isoformat(),
            "counterparty": COUNTERPARTIES[RNG.integers(len(COUNTERPARTIES))],
            "book": BOOKS[RNG.integers(len(BOOKS))],
        })
    cust = pd.concat([cust, pd.DataFrame(extra)], ignore_index=True)

    # 9) Malformed rows for the data-quality layer to REJECT at load.
    bad = pd.DataFrame([
        {"trade_id": "", "account_id": "ACC001", "ticker": "AAPL", "cusip": "037833100",
         "side": "BUY", "quantity": 100, "price": 200.0, "currency": "USD",
         "trade_date": td.date().isoformat(), "settle_date": _business_day(td, 2).date().isoformat(),
         "counterparty": "GSCO", "book": "EQ-CASH-01"},                       # missing key
        {"trade_id": "T8000001", "account_id": "ACC002", "ticker": "MSFT", "cusip": "594918104",
         "side": "BUY", "quantity": -500, "price": 410.0, "currency": "USD",
         "trade_date": td.date().isoformat(), "settle_date": _business_day(td, 2).date().isoformat(),
         "counterparty": "JPMS", "book": "EQ-CASH-01"},                       # negative qty
        {"trade_id": "T8000002", "account_id": "ACC003", "ticker": "AMZN", "cusip": "023135106",
         "side": "HOLD", "quantity": 300, "price": 0.0, "currency": "USD",
         "trade_date": td.date().isoformat(), "settle_date": "not-a-date",
         "counterparty": "CITI", "book": "EQ-CASH-01"},                       # bad side, zero price, bad date
    ])
    cust = pd.concat([cust, bad], ignore_index=True)

    return internal, cust


if __name__ == "__main__":
    import os
    os.makedirs("data", exist_ok=True)
    internal, cust = generate()
    internal.to_csv("data/internal_ledger.csv", index=False)
    cust.to_csv("data/custodian_confirms.csv", index=False)
    print(f"internal_ledger.csv:    {len(internal)} rows")
    print(f"custodian_confirms.csv: {len(cust)} rows")

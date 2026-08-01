"""Unit tests for the reconciliation engine."""
import pandas as pd
import pytest

from trade_recon.ingest import validate
from trade_recon.recon import reconcile
from trade_recon.classify import classify
from trade_recon.scoring import score


def _row(tid, **kw):
    base = dict(trade_id=tid, account_id="ACC001", ticker="AAPL", cusip="037833100",
                side="BUY", quantity=100, price=200.0, currency="USD",
                trade_date="2026-07-30", settle_date="2026-08-03",
                counterparty="GSCO", book="EQ-CASH-01")
    base.update(kw)
    return base


def test_ingest_rejects_bad_records():
    df = pd.DataFrame([
        _row("T1"),                       # good
        _row("", ),                       # missing key
        _row("T2", quantity=-5),          # negative qty
        _row("T3", price=0),              # non-positive price
        _row("T4", side="HOLD"),          # invalid side
        _row("T5", settle_date="nope"),   # bad date
    ])
    clean, rej = validate(df, "test")
    assert len(clean) == 1
    assert len(rej) == 5
    assert set(rej["reject_reason"]) == {
        "MISSING_TRADE_ID", "NON_POSITIVE_QUANTITY", "NON_POSITIVE_PRICE",
        "INVALID_SIDE", "UNPARSEABLE_DATE",
    }


def test_clean_match_produces_no_break():
    internal, _ = validate(pd.DataFrame([_row("T1")]), "int")
    custodian, _ = validate(pd.DataFrame([_row("T1")]), "cust")
    breaks = reconcile(internal, custodian)
    assert breaks.empty


def test_price_break_within_tolerance_ignored():
    internal, _ = validate(pd.DataFrame([_row("T1", price=100.00)]), "int")
    custodian, _ = validate(pd.DataFrame([_row("T1", price=100.001)]), "cust")  # < 1bp
    assert reconcile(internal, custodian).empty


def test_price_break_detected():
    internal, _ = validate(pd.DataFrame([_row("T1", price=100.0)]), "int")
    custodian, _ = validate(pd.DataFrame([_row("T1", price=105.0)]), "cust")
    breaks = reconcile(internal, custodian)
    assert list(breaks["break_type"]) == ["PRICE_BREAK"]


def test_missing_confirm_and_unbooked():
    internal, _ = validate(pd.DataFrame([_row("T1"), _row("T2")]), "int")
    custodian, _ = validate(pd.DataFrame([_row("T1"), _row("T9", trade_id="T9")]), "cust")
    breaks = reconcile(internal, custodian)
    types = set(breaks["break_type"])
    assert "MISSING_CONFIRM" in types      # T2 booked, not confirmed
    assert "UNBOOKED_TRADE" in types       # T9 confirmed, not booked


def test_side_break_scores_critical_when_large_notional():
    internal, _ = validate(pd.DataFrame([_row("T1", side="BUY", quantity=20000, price=500)]), "int")
    custodian, _ = validate(pd.DataFrame([_row("T1", side="SELL", quantity=20000, price=500)]), "cust")
    breaks = score(classify(reconcile(internal, custodian)))
    assert breaks.iloc[0]["break_type"] == "SIDE_BREAK"
    assert breaks.iloc[0]["severity"] == "CRITICAL"


def test_classification_assigns_queue():
    internal, _ = validate(pd.DataFrame([_row("T1", price=100)]), "int")
    custodian, _ = validate(pd.DataFrame([_row("T1", price=120)]), "cust")
    out = classify(reconcile(internal, custodian))
    assert out.iloc[0]["resolution_queue"] == "Middle Office - Pricing"

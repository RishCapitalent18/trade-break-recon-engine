# Trade-Break Reconciliation & Exception Engine

**[Live demo -> trade-break-recon-engine.streamlit.app](https://trade-break-recon-engine-gwmbmwnev2uphgwqrjst7j.streamlit.app/)**

> Automated end-of-day reconciliation that matches an internal trade ledger against custodian confirmations, detects and classifies every break, and ranks exceptions by financial severity so a trade-support desk clears the riskiest ones first.

An end-of-day reconciliation pipeline for a capital-markets **Operations / trade-support**
desk. It matches an internal trade ledger against custodian / counterparty
confirmations, detects and classifies **breaks (exceptions)**, ranks them by a
notional-weighted **severity score**, and produces an **audit-ready exception
report** plus an interactive dashboard.

Built with Python (pandas), Streamlit, and pytest. On a 1,000-trade book it clears
~90% straight through, surfaces the critical breaks (~$107M notional at risk) in
under 3 seconds, and rejects malformed records at load.

Built to mirror the daily workflow of a trade-support analyst: *ingest two sources,
reject bad data at load, match, investigate breaks worst-first, and route each
exception to the right resolution queue.*

---

## Why this exists (the Operations problem)

Every day, a firm's own booking system and its custodians/counterparties send
overlapping records of the same trades. They rarely agree perfectly. The gaps -
missing confirmations, unbooked trades, price/quantity/settlement-date
differences, side or currency errors - are **reconciliation breaks**, and clearing
them before settlement is core Operations work. Unresolved breaks create
settlement fails, financial exposure, and audit findings.

This engine automates the detection, classification, prioritisation, and
audit-logging of those breaks.

## What it does

| Stage | Module | What happens |
|-------|--------|--------------|
| **1. Ingest + DQ** | `trade_recon/ingest.py` | Schema + business-rule validation. Malformed rows (missing key, non-positive qty/price, invalid side, unparseable date) are **rejected at load** with a reason, so recon never stalls on bad inputs. |
| **2. Reconcile** | `trade_recon/recon.py` | Two-way `trade_id` match -> matched / internal-only / custodian-only. Matched pairs compared field-by-field with tolerances (1bp price tolerance so immaterial rounding doesn't raise false breaks). |
| **3. Classify** | `trade_recon/classify.py` | Each break mapped to a probable **root cause** and a **resolution queue** (e.g. price break -> Middle Office - Pricing; side flip -> Trade Capture - URGENT). |
| **4. Score** | `trade_recon/scoring.py` | Notional-weighted **severity score (0-100)** blending break-type materiality, exposure size, and aging -> CRITICAL / HIGH / MEDIUM / LOW. |
| **5. Report** | `trade_recon/pipeline.py` | Writes `breaks_report.csv`, `rejects_report.csv`, and a JSON **audit log** (`run_summary.json`). |
| **6. Dashboard** | `app/streamlit_app.py` | KPIs, break-type & severity charts, a filterable exception blotter, and a downloadable report. |

### Break types detected
`MISSING_CONFIRM` | `UNBOOKED_TRADE` | `PRICE_BREAK` | `QUANTITY_BREAK` |
`SETTLEDATE_BREAK` | `SIDE_BREAK` | `CURRENCY_BREAK` | `DUPLICATE_CONFIRM`

## Sample results (1,000 trades, synthetic)

- **Match rate:** ~89.7% clean straight-through matches
- **115 breaks** across 8 types, **3 CRITICAL**, **~$107M notional at risk**
- **3 malformed records** rejected at load by the data-quality layer
- Full run in **< 3 seconds**

## Quickstart

```bash
pip install -r requirements.txt

# 1) generate synthetic data + run the full pipeline (writes to reports/)
python run_pipeline.py

# 2) launch the dashboard
streamlit run app/streamlit_app.py

# 3) run the tests
pytest -q
```

## Design notes an Operations reviewer will care about

- **Tolerance-based matching** - a price within 1 basis point is treated as a
  match, not a break, to avoid drowning the desk in economically-immaterial noise.
- **Reject-at-load data quality** - bad records are quarantined with a reason and
  never enter the recon, so a single malformed file can't corrupt the day's numbers.
- **Worst-first prioritisation** - severity blends *what kind* of break, *how big*
  the notional, and *how long* it's been open, so a $3M side-flip outranks a
  $20k stale-price difference.
- **Audit trail** - every run emits a timestamped JSON summary (counts, notional,
  DQ rejects, parameters, runtime) suitable for a control log.
- **Deterministic + tested** - seeded data generation and a pytest suite covering
  ingest rejection, tolerance logic, and break detection.

## Repo layout

```
trade-break-recon-engine/
|-- run_pipeline.py            # CLI: generate data + run pipeline
|-- requirements.txt
|-- trade_recon/
|   |-- generate_data.py       # synthetic internal ledger + custodian confirms
|   |-- ingest.py              # data-quality validation / reject-at-load
|   |-- recon.py               # matching + break detection
|   |-- classify.py            # root-cause + resolution-queue mapping
|   |-- scoring.py             # notional-weighted severity model
|   `-- pipeline.py            # orchestration + audit log
|-- app/streamlit_app.py       # interactive exception dashboard
|-- tests/test_recon.py        # unit tests
|-- data/                      # generated CSVs
`-- reports/                   # breaks_report.csv, rejects_report.csv, run_summary.json
```

> Data is fully synthetic and generated locally. No proprietary or firm data is used.

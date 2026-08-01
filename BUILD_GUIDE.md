# Build It Yourself - Trade-Break Reconciliation Engine (Windows / PowerShell)

The goal isn't to paste a finished repo. It's for **you** to build this stage by
stage, run it after each step, and make the design calls yourself - so in an
interview you're explaining *your* engine, not a download.

The completed files in `trade_recon/` are your **answer key**. Try each stage
first; peek only when stuck. Where you see **YOUR CALL**, stop and decide the
value yourself - those are the choices interviewers probe.

---

## Step 0 - Set up the project (PowerShell)

Open **PowerShell** and run these one block at a time.

```powershell
# pick where it lives - your own Documents, not the app folder
cd $HOME\Documents
mkdir trade-recon
cd trade-recon

# create a virtual environment so installs stay local to this project
python -m venv .venv
.\.venv\Scripts\Activate.ps1        # your prompt should now show (.venv)

# if activation is blocked, run this once, then retry the line above:
#   Set-ExecutionPolicy -Scope CurrentUser RemoteSigned

python -m pip install --upgrade pip
pip install pandas numpy streamlit plotly pytest

# folder layout
mkdir trade_recon, app, tests, data, reports
New-Item trade_recon\__init__.py -ItemType File
```

Create files in PowerShell however you like. Two easy ways:
- `notepad trade_recon\generate_data.py` (type/paste, save, close), or
- open the whole folder in VS Code: `code .`

**Checkpoint:** `python --version` prints 3.10+ and your prompt shows `(.venv)`.

---

## Step 1 - Generate realistic data (`trade_recon/generate_data.py`)

**What you're building:** two end-of-day files an Operations desk reconciles - an
internal ledger and custodian confirmations - where the custodian file is
*deliberately* seeded with breaks so your engine has something to catch.

**Think it through before you write:**
- What fields describe a trade? (id, account, ticker/cusip, side, quantity, price,
  currency, trade date, settle date, counterparty, book)
- Equities settle **T+2** - settle_date = trade_date + 2 business days.
- What kinds of breaks happen in real life? Missing confirms, unbooked trades,
  price/quantity/settle-date differences, side flips, currency errors, duplicates.

**YOUR CALL:** the break rates. Start with ~2-3% each. Too high and it's
unrealistic; too low and there's nothing to see. Also inject ~3 *malformed* rows
(blank id, negative quantity, price 0, bad date) - Step 2 will reject those.

Build it, then run:

```powershell
python trade_recon\generate_data.py
```

**Checkpoint:** `data\internal_ledger.csv` (~1000 rows) and
`data\custodian_confirms.csv` exist. Open them in Excel and eyeball a few breaks.
*(Answer key: `trade_recon/generate_data.py`.)*

---

## Step 2 - Reject bad data at load (`trade_recon/ingest.py`)

**What you're building:** a validation layer that checks every row *before*
reconciliation and quarantines the bad ones with a reason. This is the single most
"Operations-minded" idea in the project - a corrupt file must never poison the
day's numbers.

**Rules to enforce:** non-blank `trade_id`; numeric & positive `quantity` and
`price`; `side` in {BUY, SELL}; parseable dates. Anything failing -> a rejects table
with a `reject_reason` code.

**Try it in the REPL** (this is how you'll demo understanding):

```powershell
python
```
```python
import pandas as pd
from trade_recon.ingest import validate
df = pd.read_csv("data/custodian_confirms.csv", dtype={"trade_id": str})
clean, rejects = validate(df, "custodian")
print(len(clean), "clean /", len(rejects), "rejected")
print(rejects[["trade_id","reject_reason"]])
exit()
```

**Checkpoint:** exactly your ~3 malformed rows show up as rejects, each with the
right reason. *(Answer key: `trade_recon/ingest.py`.)*

---

## Step 3 - Match and detect breaks (`trade_recon/recon.py`)

**What you're building:** the core. Outer-join internal vs custodian on `trade_id`
-> three groups: **matched**, **internal-only** (missing confirm), **custodian-only**
(unbooked trade). For matched pairs, compare each field and emit a break when they
disagree.

**YOUR CALL - the price tolerance.** Real prices differ by rounding. If you flag
*every* sub-penny difference you bury the desk in noise. Pick a relative tolerance
(1 basis point = 0.0001 is a defensible default) and be ready to justify it:
*"Below a basis point it's rounding, not an economic break."*

**Checkpoint:**

```powershell
python
```
```python
from trade_recon.ingest import validate
from trade_recon.recon import reconcile, match_stats
import pandas as pd
i,_ = validate(pd.read_csv("data/internal_ledger.csv",   dtype={"trade_id":str}), "int")
c,_ = validate(pd.read_csv("data/custodian_confirms.csv", dtype={"trade_id":str}), "cust")
b = reconcile(i, c)
print(match_stats(i, c, b))
print(b["break_type"].value_counts())
exit()
```
You should see a match rate near 90% and a spread of break types.
*(Answer key: `trade_recon/recon.py`.)*

---

## Step 4 - Classify and score (`classify.py` + `scoring.py`)

**Classify:** map each break type to a plain-English **root cause** and a
**resolution queue** (who fixes it). A price break -> Middle Office/Pricing; a side
flip -> Trade Capture, urgent.

**Score - this is where you show judgment.** A desk has limited hours; you rank
breaks so the riskiest get worked first. Blend three things into a 0-100 score:

**YOUR CALL - the severity model.**
- *Break-type weight:* which break is economically worst? A **side flip** (you
  think you bought, you actually sold) or a **currency error** is far worse than a
  small stale price. Rank them yourself.
- *Notional weight:* bigger exposure = higher priority (cap it so one giant trade
  doesn't dominate).
- *Aging:* older open breaks climb.
- *Buckets:* where do CRITICAL / HIGH / MEDIUM / LOW cut off?

Own these numbers - "why is this CRITICAL?" is the most likely follow-up question.

*(Answer key: `trade_recon/classify.py`, `trade_recon/scoring.py`.)*

---

## Step 5 - Wire it together (`pipeline.py`) and run

**What you're building:** one `run()` that does ingest -> reconcile -> classify ->
score, then writes `reports/breaks_report.csv`, `reports/rejects_report.csv`, and a
JSON **audit log** (`run_summary.json`) with counts, notional-at-risk, DQ rejects,
params, and runtime.

Add a `run_pipeline.py` at the repo root that generates data if missing, then runs:

```powershell
python run_pipeline.py
```

**Checkpoint:** the JSON summary prints; `reports\` fills with three files. Open
`run_summary.json` - those are the numbers you'll quote to a recruiter.
*(Answer key: `trade_recon/pipeline.py`, `run_pipeline.py`.)*

---

## Step 6 - The dashboard (`app/streamlit_app.py`)

```powershell
streamlit run app\streamlit_app.py
```
A browser tab opens with KPIs, break charts, and a filterable exception blotter.
Filter to CRITICAL and watch the biggest-notional breaks rise to the top - that's
your severity model working.
*(Answer key: `app/streamlit_app.py`.)*

---

## Step 7 - Prove it works (`tests/test_recon.py`)

```powershell
pytest -q
```
Tests are how you *know* the logic holds - a clean match raises no break, a
sub-tolerance price difference is ignored, a real one is caught, a side flip on big
notional scores CRITICAL. Write a couple yourself before reading the key.
*(Answer key: `tests/test_recon.py`.)*

---

## Make it genuinely yours (do at least two)

These turn it from "followed a guide" into "I designed this," and each gives you a
real answer to "what would you add?"

1. **Add bonds.** Bonds quote in price-per-100 and settle **T+1**, not T+2. Add a
   `product_type` field and make the generator and the T+N settle logic depend on
   it. Now your engine handles equities *and* fixed income.
2. **Add a new break type.** e.g. `COUNTERPARTY_BREAK` (same trade, different
   counterparty on each side) - add detection, a root cause, and a severity weight.
3. **Retune severity** to your own thesis and defend it - e.g. make aging matter
   more because unresolved breaks past settlement become fails.
4. **Position-level recon.** Instead of trade-by-trade, aggregate to net position
   per (account, security) and reconcile balances - a different, common flavour of
   the same job.

Change something, rerun `python run_pipeline.py`, and watch the numbers move. When
you can explain *why* they moved, the project is yours.

---

## Honest framing (important)

You don't need to claim you wrote every line unaided. The truthful, strong version
is: *"I built this to learn Operations reconciliation. I made the design decisions -
the matching tolerance, the severity model, the break taxonomy - and I extended it
to handle bonds."* That's real, and it's exactly what they're hiring for.

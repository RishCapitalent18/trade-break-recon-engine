"""CLI entry point: generate data (if missing) and run the full reconciliation."""
import os
from trade_recon import generate_data
from trade_recon.pipeline import run

if __name__ == "__main__":
    if not (os.path.exists("data/internal_ledger.csv") and os.path.exists("data/custodian_confirms.csv")):
        os.makedirs("data", exist_ok=True)
        internal, cust = generate_data.generate()
        internal.to_csv("data/internal_ledger.csv", index=False)
        cust.to_csv("data/custodian_confirms.csv", index=False)
        print("Generated synthetic ledger + custodian files.")
    res = run()
    import json
    print(json.dumps(res["summary"], indent=2))

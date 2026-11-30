import csv
from datetime import date, timedelta
from pathlib import Path

REFERENCE_PATH = (
    Path(__file__).resolve().parent.parent
    /"data"/"reference"/"expiry_reference.csv"
)

def estimate_storage_check_date(name,purchase_date,storage):
    with REFERENCE_PATH.open(encoding="utf-8-sig",newline="") as file:
        for row in csv.DictReader(file):
            if row["ingredient_name"] != name or row["storage"] != storage:
                continue

            days = row["purchase_based_days"].strip()
            if not days:
                return None

            purchase_on = date.fromisoformat(purchase_date)
            return (purchase_on + timedelta(days=int(days))).isoformat()

    return None
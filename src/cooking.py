import sqlite3

DB_PATH = "db/eatfresh.db"
BASIC_ITEMS = ["소금", "간장", "설탕", "후추", "참기름"]

def check_shortage(needs):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    shortages = []
    for need in needs:
        row = conn.execute(
            "SELECT SUM(quantity) AS total FROM ingredients WHERE name = ? AND unit = ?",
            (need["name"], need["unit"]),
        ).fetchone()

        have = row["total"] or 0
        if have < need["amount"]:
            shortages.append({
                "name": need["name"],
                "need": need["amount"],
                "have": have,
                "lack": need["amount"] - have,
                "unit": need["unit"],
            })

    conn.close()
    return shortages


def complete_cooking(needs):
    shortages = check_shortage(needs)

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    for need in needs:
        if need["name"] in BASIC_ITEMS:
            continue

        row = conn.execute()
    
        left = need["amount"]

        rows = conn.execute(
            "SELECT id, quantity FROM ingredients "
            "WHERE name = ? AND unit = ? AND quantity > 0 "
            "ORDER BY expiry_date",
            (need["name"], need["unit"]),
        ).fetchall()

        for row in rows:
            if left <= 0:
                break
            use = min(row["quantity"], left)
            conn.execute(
                "UPDATE ingredients SET quantity = quantity - ? WHERE id = ?",
                (use, row["id"]),
            )
            left = left - use

    conn.commit()
    conn.close()

    return {"completed": True, "shortages": shortages}
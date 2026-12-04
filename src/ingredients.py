import sqlite3

DB_PATH = "db/eatfresh.db"


def get_ingredients():

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row


    rows = conn.execute(
        "SELECT * FROM ingredients WHERE quantity > 0 ORDER BY expiry_date"
    ).fetchall()


    conn.close()


    result = []
    for row in rows:
        result.append(dict(row))


    return result


def save_ingredients(items):
    conn = sqlite3.connect(DB_PATH)

    for item in items:
        conn.execute(
            "INSERT INTO ingredients (name, quantity, unit, storage, purchase_date, expiry_date) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                item["name"],
                item["quantity"],
                item["unit"],
                item.get("storage", "냉장"),
                item.get("purchase_date"),
                item.get("expiry_date"),
            ),
        )

    conn.commit()
    conn.close()
    return len(items)

def update_quantity(ingredient_id, quantity):
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "UPDATE ingredients SET quantity = ? WHERE id = ?",
        (quantity, ingredient_id),
    )
    conn.commit()
    conn.close()


def delete_ingredient(ingredient_id):
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "DELETE FROM ingredients WHERE id = ?",
        (ingredient_id,),
    )
    conn.commit()
    conn.close()
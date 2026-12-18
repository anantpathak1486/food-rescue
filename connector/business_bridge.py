"""The only file that touches the business side's database. If its tables change, change them here.

The business side has no 'create business' or 'create item' endpoint, so the connector writes
to the `businesses` and `food_items` tables directly (SQLite, short transactions)."""
import sqlite3
from pathlib import Path


class BridgeError(Exception):
    pass


def _con(db):
    if not Path(db).exists():
        raise BridgeError("The business database does not exist yet. Start everything with start_all.py "
                          "(it creates and seeds it), or run seed_db.py once.")
    con = sqlite3.connect(db, timeout=10)
    con.row_factory = sqlite3.Row
    return con


def _tables_ok(con):
    names = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not {"businesses", "food_items"} <= names:
        raise BridgeError("The business database has no tables. Run seed_db.py once.")


def create_business(db, name, business_type, address, phone, latitude, longitude):
    con = _con(db)
    try:
        _tables_ok(con)
        cur = con.execute(
            "INSERT INTO businesses (name, business_type, address, phone, latitude, longitude, pickup_start, pickup_end)"
            " VALUES (?,?,?,?,?,?,'18:00','20:00')", (name, business_type, address, phone, latitude, longitude))
        con.commit()
        return cur.lastrowid
    finally:
        con.close()


def delete_business(db, business_id):
    """Undo create_business if the user row could not be saved afterwards."""
    con = _con(db)
    try:
        con.execute("DELETE FROM businesses WHERE id=?", (business_id,))
        con.commit()
    finally:
        con.close()


def business_exists(db, business_id):
    try:
        con = _con(db)
    except BridgeError:
        return False
    try:
        return con.execute("SELECT 1 FROM businesses WHERE id=?", (business_id,)).fetchone() is not None
    except sqlite3.OperationalError:
        return False
    finally:
        con.close()


def create_item(db, business_id, name, unit_price=None, category=None, unit="piece"):
    """Returns the new item as a dict, or None if the business already has an item with that name."""
    con = _con(db)
    try:
        _tables_ok(con)
        try:
            cur = con.execute("INSERT INTO food_items (business_id, name, category, unit_price, unit) VALUES (?,?,?,?,?)",
                              (business_id, name, category, unit_price, unit))
        except sqlite3.IntegrityError:
            return None
        con.commit()
        return {"id": cur.lastrowid, "name": name, "unit_price": unit_price}
    finally:
        con.close()

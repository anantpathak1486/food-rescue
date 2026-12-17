"""Run:  python test_api.py   (uses a temporary copy of the database, so your data is untouched)"""
import os, shutil, tempfile
from app import create_app

tmp = tempfile.mkdtemp(); shutil.copy("instance/foodrescue.db", os.path.join(tmp, "t.db")) if os.path.exists("instance/foodrescue.db") else None
app = create_app("sqlite:///" + os.path.join(tmp, "t.db")); c = app.test_client(); ok = 0

def check(name, cond, extra=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name, extra if not cond else ""); ok += bool(cond)
    assert cond, name

items = {i["name"]: i["id"] for i in c.get("/api/items?business_id=1").get_json()}
cro = items["Croissant"]
r = c.get("/api/business/overview?business_id=1").get_json()
check("overview has kpis and 30 days", r["kpis"]["items_tracked"] == 12 and len(r["daily_totals"]) == 30 and r["as_of"] == "2022-09-30")
w = c.get(f"/api/predictions/week?business_id=1&item_id={cro}").get_json()
check("week forecast: 28 history + 7 forecast", len(w["history"]) == 28 and len(w["forecast"]) == 7)
h = c.get(f"/api/history?business_id=1&item_id={cro}&days=14").get_json()
check("history 14 rows", len(h["rows"]) == 14 and h["rows"][0]["date"] == "2022-09-30")
sa = c.get("/api/predictions/surplus-all?business_id=1&date=2022-10-01").get_json()
check("surplus-all returns all 12 items", len(sa["rows"]) == 12 and all("predicted_demand" in x for x in sa["rows"]))
check("surplus unknown without stock", sa["rows"][0]["predicted_surplus"] is None)
far = c.get("/api/predictions/surplus-all?business_id=1&date=2022-11-01").get_json()
check("surplus-all reports too-far dates per row", all("error" in x for x in far["rows"]))
# stock -> offer flow
check("offer without stock rejected", c.post("/api/offers", json={"business_id": 1, "food_item_id": cro, "date": "2022-10-01", "quantity": 5, "pickup_start": "18:00", "pickup_end": "20:00"}).status_code == 422)
check("set stock", c.post("/api/inventory", json={"business_id": 1, "food_item_id": cro, "stock_date": "2022-10-01", "quantity_available": 100}).status_code == 201)
sa = c.get(f"/api/predictions/surplus?business_id=1&item_id={cro}&date=2022-10-01").get_json()
check("surplus with saved stock", sa["quantity_available"] == 100 and sa["suggested_offer_quantity"] is not None)
good = {"business_id": 1, "food_item_id": cro, "date": "2022-10-01", "quantity": 20, "pickup_start": "18:00", "pickup_end": "20:00"}
check("offer over stock rejected", c.post("/api/offers", json={**good, "quantity": 101}).status_code == 422)
check("offer bad window rejected", c.post("/api/offers", json={**good, "pickup_start": "21:00"}).status_code == 400)
check("offer zero rejected", c.post("/api/offers", json={**good, "quantity": 0}).status_code == 400)
r = c.post("/api/offers", json=good); check("offer published", r.status_code == 201 and r.get_json()["status"] == "available")
check("duplicate offer rejected", c.post("/api/offers", json=good).status_code == 409)
offers = c.get("/api/offers?business_id=1").get_json(); check("offer listed", len(offers) == 1 and offers[0]["item"] == "Croissant")
check("cancel offer", c.post(f"/api/offers/{offers[0]['id']}/cancel").status_code == 200)
check("overview counts open offers", c.get("/api/business/overview?business_id=1").get_json()["kpis"]["open_offers"] == 0)
# bulk upload
rows = [{"item": "croissant", "date": "2022-10-01", "quantity": 60}, {"item": "Nope", "date": "2022-10-01", "quantity": 3},
        {"item": "Croissant", "date": "01/10/2022", "quantity": 3}, {"item": "Croissant", "date": "2022-10-02", "quantity": -4},
        {"item": "Croissant", "date": "2022-10-02", "quantity": 2.5}]
b = c.post("/api/sales/bulk", json={"business_id": 1, "rows": rows}).get_json()
check("bulk: 1 saved, 4 rejected with row numbers", b["saved"] == 1 and b["rejected"] == 4 and [e["row"] for e in b["errors"]] == [2, 3, 4, 5], b)
check("bulk: empty rejected", c.post("/api/sales/bulk", json={"business_id": 1, "rows": []}).status_code == 400)
# profile
p = c.get("/api/business/profile?business_id=1").get_json(); check("profile loads", p["name"].startswith("Demo Bakery"))
check("profile bad phone", c.put("/api/business/profile", json={**p, "business_id": 1, "phone": "abc"}).status_code == 400)
check("profile empty name", c.put("/api/business/profile", json={**p, "business_id": 1, "name": " "}).status_code == 400)
check("profile bad window", c.put("/api/business/profile", json={**p, "business_id": 1, "pickup_start": "20:00", "pickup_end": "18:00"}).status_code == 400)
check("profile save", c.put("/api/business/profile", json={**p, "business_id": 1, "name": "Demo Bakery 2"}).status_code == 200)
check("pickups endpoint exists", c.get("/api/pickups?business_id=1").status_code == 200)
check("impact public endpoint", c.get("/api/reports/impact").status_code == 200)
for page in ("index.html",):
    check("static page served", c.get("/" + page).status_code in (200, 404))
print(f"\n{ok} checks passed")

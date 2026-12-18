"""End-to-end test: real business side (on a temporary copy of its database) + the gateway.
    python test_connector.py        (needs business-side/api/demand_model.joblib and instance/foodrescue.db, i.e. run start_all.py once)"""
import os, shutil, subprocess, sys, tempfile, time
from pathlib import Path
import requests
from config import ROOT, Settings
from gateway import create_app

API = ROOT / "business-side" / "api"
tmp = Path(tempfile.mkdtemp())
shutil.copy2(API / "instance" / "foodrescue.db", tmp / "biz.db")
env = {**os.environ, "DATABASE_URL": "sqlite:///" + str(tmp / "biz.db")}
biz = subprocess.Popen([sys.executable, "-m", "flask", "--app", "app", "run", "--port", "5077"], cwd=API, env=env,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
ok = 0
def check(name, cond, extra=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name, "" if cond else extra); ok += bool(cond); assert cond, name
try:
    for _ in range(40):
        try:
            if requests.get("http://127.0.0.1:5077/api/health", timeout=1).ok: break
        except requests.RequestException: time.sleep(0.5)
    st = Settings(business_url="http://127.0.0.1:5077", business_db=str(tmp / "biz.db"), users_db=str(tmp / "users.db"), secret="test")
    c = create_app(st).test_client()
    ORIGIN = {"Origin": "http://localhost:5500"}
    reg = lambda **o: c.post("/auth/register", json={"role": "BUSINESS", "full_name": "Asha Rao", "email": "asha@example.com", "phone": "+91 98765 43210",
        "password": "Passw0rd!", "address": "12 MG Road, Bengaluru", "business_name": "Asha Bakery", "business_type": "Bakery", **o}, headers=ORIGIN)
    A = lambda t: {"Authorization": "Bearer " + t}

    r = reg(); d = r.get_json()
    check("business registers (201, token, new business_id)", r.status_code == 201 and d["token"] and d["business_id"] and d["business_id"] != 1, d)
    check("CORS allows the login page origin", r.headers.get("Access-Control-Allow-Origin") == "http://localhost:5500")
    check("CORS refuses other origins", "Access-Control-Allow-Origin" not in c.get("/auth/health", headers={"Origin": "http://evil.example"}).headers)
    tok, bid = d["token"], d["business_id"]
    check("business row exists on the business side", requests.get(f"http://127.0.0.1:5077/api/business/profile?business_id={bid}").json()["name"] == "Asha Bakery")
    check("duplicate email -> 409", reg().status_code == 409)
    check("bad fields -> 400 with field names", set(reg(email="x", phone="1", password="abc").get_json()["fields"]) == {"email", "phone", "password"})
    check("honeypot refused", reg(website="spam", email="b@example.com").status_code == 400)
    check("email-available", c.get("/auth/email-available?email=asha@example.com").get_json()["available"] is False)
    ngo = c.post("/auth/register", json={"role": "NGO", "full_name": "Ravi K", "email": "ngo@example.com", "phone": "9876543210", "password": "Passw0rd!",
        "address": "5 Church St, Bengaluru", "org_name": "Helping Hands", "contact_person": "Ravi K", "storage_capacity": "250"}).get_json()
    check("NGO registers with no business row", ngo["role"] == "NGO" and ngo["business_id"] is None)

    check("login ok", c.post("/auth/login", json={"email": "ASHA@example.com", "password": "Passw0rd!"}).status_code == 200)
    check("login wrong password -> 401", c.post("/auth/login", json={"email": "asha@example.com", "password": "nope1234"}).status_code == 401)
    check("/auth/me with token", c.get("/auth/me", headers=A(tok)).get_json()["email"] == "asha@example.com")
    check("/auth/me bad token -> 401", c.get("/auth/me", headers=A(tok + "x")).status_code == 401)

    check("api without token -> 401", c.get("/api/items").status_code == 401)
    check("NGO token -> 403 on business api", c.get("/api/items", headers=A(ngo["token"])).status_code == 403)
    check("new business starts with no items", c.get("/api/items", headers=A(tok)).get_json() == [])
    it = c.post("/api/items", json={"name": "Croissant", "unit_price": 1.1}, headers=A(tok))
    check("add item works", it.status_code == 201); iid = it.get_json()["id"]
    check("duplicate item -> 409", c.post("/api/items", json={"name": "Croissant"}, headers=A(tok)).status_code == 409)
    items = c.get("/api/items", headers=A(tok)).get_json()
    check("item forecastable (name matches trained model)", items[0]["forecastable"] is True)

    # isolation: the browser asks for business 1 (demo) but must get its own
    check("business_id in query is ignored", c.get("/api/items?business_id=1", headers=A(tok)).get_json()[0]["id"] == iid)
    s = c.post("/api/sales", json={"business_id": 1, "food_item_id": 1, "sale_date": "2022-09-01", "quantity_sold": 3}, headers=A(tok))
    check("cannot write sales into another business (body business_id overridden)", s.status_code == 404, s.get_json())
    check("sale into own item works", c.post("/api/sales", json={"business_id": 1, "food_item_id": iid, "sale_date": "2022-09-01", "quantity_sold": 3}, headers=A(tok)).status_code == 201)
    check("another business's item id is refused", c.get("/api/history?item_id=1", headers=A(tok)).status_code == 404)
    p = c.put("/api/business/profile", json={"business_id": 1, "name": "Mine now"}, headers=A(tok))
    check("profile PUT hits own business only", requests.get("http://127.0.0.1:5077/api/business/profile?business_id=1").json()["name"].startswith("Demo Bakery")
          and requests.get(f"http://127.0.0.1:5077/api/business/profile?business_id={bid}").json()["name"] == "Mine now")
    check("cancelling someone else's offer -> 404", c.post("/api/offers/1/cancel", headers=A(tok)).status_code == 404)

    # guards for business-side crashes
    check("bad pickup time rejected", c.put("/api/business/profile", json={"name": "x", "pickup_start": "ab:cd", "pickup_end": "zz:zz"}, headers=A(tok)).status_code == 400)
    check("null pickup time rejected (was a 500)", c.put("/api/business/profile", json={"name": "x", "pickup_start": None, "pickup_end": None}, headers=A(tok)).status_code == 400)
    check("non-object bulk row rejected (was a 500)", c.post("/api/sales/bulk", json={"rows": [5]}, headers=A(tok)).status_code == 400)
    check("huge quantity rejected (was a 500)", c.post("/api/inventory", json={"food_item_id": iid, "stock_date": "2022-10-01", "quantity_available": 10**20}, headers=A(tok)).status_code == 400)
    check("array body rejected (was a 500)", c.post("/api/offers", json=[1, 2], headers=A(tok)).status_code == 400)
    check("unlisted endpoint not proxied", c.get("/api/reports/impact", headers=A(tok)).status_code == 404)

    # pages through the gateway
    pg = c.get("/business_overview.html"); check("business page served via gateway", pg.status_code == 200 and b"<html" in pg.data.lower())
    check("api.js served via gateway", c.get("/api.js").status_code == 200)
    check("handoff page served", c.get("/handoff.html").status_code == 200)
    check("/login.html redirects to the login page", c.get("/login.html").headers["Location"] == st.login_url)
    check("path tricks refused", c.get("/..%2f..%2fsecret.py").status_code == 404)

    # throttle
    for _ in range(5): c.post("/auth/login", json={"email": "asha@example.com", "password": "bad12345"})
    check("login throttled after 5 failures", c.post("/auth/login", json={"email": "asha@example.com", "password": "Passw0rd!"}).status_code == 429)
    # business side down
    biz.terminate(); biz.wait(); time.sleep(0.5)
    check("business side down -> clear 502", c.get("/api/items", headers=A(tok)).status_code == 502)
    print(f"\n{ok} checks passed")
finally:
    biz.terminate()

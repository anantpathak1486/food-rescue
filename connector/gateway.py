"""Connector gateway: sits between the login page (localhost:5500) and the business side (localhost:5000).

  login page --/auth/*--> gateway (5001) --writes--> connector users DB + business DB (new business row)
  business pages (served through the gateway) --/api/*--> gateway --adds the signed-in business_id--> business side

What it adds on top of the business side:
  * real accounts (hashed passwords, server-side checks, login throttling) and signed 8-hour tokens
  * the business_id always comes from the token, never from the browser, so one business cannot read or change another's data
  * the same-origin page/API proxy, so the existing business pages work unchanged
  * input guards for the requests that crash the business side (see README, section 'Faults found')
"""
import re
import sqlite3
import time
from collections import defaultdict, deque

import requests
from flask import Flask, Response, jsonify, redirect, request, send_from_directory
from flask_cors import CORS
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash

import accounts
import business_bridge as bridge
from config import HERE, Settings
from validation import EMAIL_RE, HHMM_RE, clean, normalise

MAX_INT = 10_000_000                       # business-side columns are plain integers; this keeps values sane
FRONTEND = HERE / "frontend"
# Business-side endpoints the gateway will forward, and which of them the business role may call.
ROUTES = [
    ("GET", r"/api/items"), ("GET", r"/api/history"),
    ("POST", r"/api/sales"), ("POST", r"/api/sales/bulk"), ("POST", r"/api/inventory"),
    ("GET", r"/api/predictions/(surplus|week|surplus-all)"),
    ("GET", r"/api/offers"), ("POST", r"/api/offers"), ("POST", r"/api/offers/(\d+)/cancel"),
    ("GET", r"/api/pickups"), ("GET", r"/api/business/overview"),
    ("GET", r"/api/business/profile"), ("PUT", r"/api/business/profile"),
]
# Not forwarded on purpose: /api/reports/impact (adds up every business's offers, so it is not one business's data).
PAGE_RE = re.compile(r"^[A-Za-z0-9_\-]+\.(html|js|css|png|ico|svg)$")


def create_app(settings=None):
    s = settings or Settings()
    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024          # a 5000-row CSV upload is well under this
    CORS(app, resources={r"/auth/*": {"origins": s.login_origins}}, allow_headers=["Content-Type", "Authorization"],
         methods=["GET", "POST", "OPTIONS"])
    accounts.init(s.users_db)
    signer = URLSafeTimedSerializer(s.secret, salt="frin-session-v1")
    fails = defaultdict(deque)                                    # login throttle: key -> recent failure times
    err = lambda msg, status=400, **extra: (jsonify({"error": msg, **extra}), status)

    # ---------- tokens ----------
    def issue(u):
        return signer.dumps({"uid": u["id"]})

    def current_user():
        h = request.headers.get("Authorization", "")
        if not h.startswith("Bearer "):
            return None
        try:
            data = signer.loads(h[7:], max_age=s.session_hours * 3600)
        except (BadSignature, SignatureExpired):
            return None
        u = accounts.by_id(s.users_db, data.get("uid"))
        return u if u and u["account_status"] == "ACTIVE" else None

    def session_payload(u, status=200):
        name = u["full_name"]
        return {"token": issue(u), "role": u["role"], "name": name, "business_id": u["business_id"],
                "user": accounts.public(u), "expires_in": s.session_hours * 3600}, status

    # ---------- auth ----------
    @app.get("/auth/health")
    def health():
        up = True
        try:
            up = requests.get(s.business_url + "/api/health", timeout=3).ok
        except requests.RequestException:
            up = False
        return {"gateway": "ok", "business_side": "ok" if up else "unreachable"}

    @app.get("/auth/email-available")
    def email_available():
        email = clean(request.args.get("email")).lower()
        if not EMAIL_RE.match(email):
            return {"available": None}
        return {"available": accounts.by_email(s.users_db, email) is None}

    @app.post("/auth/register")
    def register():
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return err("Send the form as JSON.")
        if clean(body.get("website")):                              # honeypot field
            return err("Registration could not be completed.")
        d, fields = normalise(body)
        if fields:
            return err("Please fix the highlighted fields.", fields=fields)
        if accounts.by_email(s.users_db, d["email"]):
            return err("That email is already registered.", 409,
                       fields={"email": "That email is already registered. Log in instead."})
        business_id = None
        try:
            if d["role"] == "BUSINESS":
                profile = {"name": d["business_name"], "type": d["business_type"], "address": d["address"],
                           "latitude": d["latitude"], "longitude": d["longitude"]}
                business_id = bridge.create_business(s.business_db, d["business_name"], d["business_type"], d["address"],
                                                     d["phone"], d["latitude"], d["longitude"])
            else:
                profile = {"name": d["org_name"], "contact_person": d["contact_person"],
                           "storage_capacity_kg": float(d["storage_capacity"]), "address": d["address"],
                           "latitude": d["latitude"], "longitude": d["longitude"]}
        except bridge.BridgeError as e:
            return err(str(e), 503)
        try:
            uid = accounts.create(s.users_db, d, generate_password_hash(d["password"]), profile, business_id)
        except sqlite3.IntegrityError:                              # two sign-ups with one email at once
            if business_id:
                bridge.delete_business(s.business_db, business_id)
            return err("That email is already registered.", 409,
                       fields={"email": "That email is already registered. Log in instead."})
        return session_payload(accounts.by_id(s.users_db, uid), 201)

    @app.post("/auth/login")
    def login():
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return err("Send the form as JSON.")
        email, password = clean(body.get("email")).lower(), str(body.get("password") or "")
        fields = {}
        if not EMAIL_RE.match(email):
            fields["email"] = "Enter the email you registered with."
        if not password:
            fields["password"] = "Enter your password."
        if fields:
            return err("Please fix the highlighted fields.", fields=fields)
        now = time.time()
        keys = (("ip", request.remote_addr), ("email", email))      # throttle per address and per account
        for k in keys:
            q = fails[k]
            while q and now - q[0] > 60:
                q.popleft()
            if len(q) >= 5:
                return err("Too many attempts. Wait a minute and try again.", 429)
        u = accounts.by_email(s.users_db, email)
        # check_password_hash runs even for unknown emails so response time does not reveal which emails exist
        ok = check_password_hash(u["password_hash"] if u else generate_password_hash("x"), password) and u
        if not ok:
            for k in keys:
                fails[k].append(now)
            return err("Wrong email or password.", 401)
        if u["account_status"] != "ACTIVE":
            return err("This account has been deactivated. Contact an administrator.", 403)
        if u["role"] == "BUSINESS" and not bridge.business_exists(s.business_db, u["business_id"]):
            return err("Your business record is missing on the business side (its database was reset). "
                       "Contact an administrator.", 409)
        return session_payload(u)

    @app.get("/auth/me")
    def me():
        u = current_user()
        return (accounts.public(u), 200) if u else err("Not signed in.", 401)

    @app.post("/auth/logout")
    def logout():
        return {"status": "ok"}                                     # tokens are stateless; the browser discards its copy

    # ---------- the add-item call the business side is missing ----------
    def add_item(u):
        d = request.get_json(silent=True)
        if not isinstance(d, dict):
            return err("Send the item as JSON.")
        name = clean(d.get("name"))
        if not (1 <= len(name) <= 120):
            return err("Item name must be 1 to 120 characters.")
        price = d.get("unit_price")
        if price is not None:
            if isinstance(price, bool) or not isinstance(price, (int, float)) or not (0 <= price <= 1_000_000):
                return err("unit_price must be a number between 0 and 1,000,000.")
        try:
            item = bridge.create_item(s.business_db, u["business_id"], name, price, clean(d.get("category")) or None)
        except bridge.BridgeError as e:
            return err(str(e), 503)
        return (jsonify(item), 201) if item else err("You already have an item with that name.", 409)

    # ---------- guards for requests that crash the business side ----------
    def guard(path, body):
        """Return an error message for input the business side would answer with a 500 (or wrongly accept)."""
        def bad_int(v):
            return isinstance(v, int) and not isinstance(v, bool) and abs(v) > MAX_INT
        for k in ("quantity", "quantity_sold", "quantity_available"):
            if bad_int(body.get(k)):
                return f"{k} must be {MAX_INT:,} or less."
        for k in ("pickup_start", "pickup_end"):
            if k in body and not (isinstance(body[k], str) and HHMM_RE.match(body[k])):
                return f"{k} must be a time like 18:30 (HH:MM, 00:00 to 23:59)."
        if path == "/api/sales/bulk":
            rows = body.get("rows")
            if isinstance(rows, list):
                if any(not isinstance(r, dict) for r in rows):
                    return "Every row must be an object with item, date and quantity."
                if any(bad_int(r.get("quantity")) for r in rows):
                    return f"quantity must be {MAX_INT:,} or less."
        return None

    # ---------- /api proxy ----------
    def forward(method, path, params, body):
        try:
            r = requests.request(method, s.business_url + path, params=params, json=body, timeout=30)
        except requests.RequestException:
            return err("The business service is not running. Start it with start_all.py.", 502)
        return Response(r.content, r.status_code, content_type=r.headers.get("Content-Type", "application/json"))

    @app.route("/api/<path:rest>", methods=["GET", "POST", "PUT"])
    def api(rest):
        path = "/api/" + rest
        if not any(m == request.method and re.fullmatch(p, path) for m, p in ROUTES + [("POST", r"/api/items")]):
            return err("Not found.", 404)
        u = current_user()
        if not u:
            return err("Please log in again.", 401)
        if u["role"] != "BUSINESS":
            return err("This area is for food businesses.", 403)
        bid = u["business_id"]
        if request.method == "POST" and path == "/api/items":
            return add_item(u)

        body = None
        if request.method in ("POST", "PUT"):
            body = request.get_json(silent=True)
            if body is None and path.endswith("/cancel"):
                body = {}
            if not isinstance(body, dict):
                return err("Send the request as a JSON object.")
            if (msg := guard(path, body)):
                return err(msg)
            body["business_id"] = bid                               # never trust the browser's business_id
        params = [(k, v) for k, v in request.args.items(multi=True) if k != "business_id"] + [("business_id", bid)]

        m = re.fullmatch(r"/api/offers/(\d+)/cancel", path)
        if m:                                                       # the business side does not check who owns an offer
            mine = requests.get(s.business_url + "/api/offers", params={"business_id": bid}, timeout=30)
            if not mine.ok or int(m.group(1)) not in {o["id"] for o in mine.json()}:
                return err("Offer not found.", 404)
        return forward(request.method, path, params, body)

    # ---------- pages: the business pages, served through the gateway so they share its origin ----------
    @app.get("/handoff.html")
    def handoff():
        return send_from_directory(FRONTEND, "handoff.html")

    @app.get("/login.html")
    def to_login():                                                 # business pages send expired sessions here
        return redirect(s.login_url)

    @app.get("/")
    def home():
        return redirect("/business_overview.html")

    @app.get("/<path:name>")
    def pages(name):
        if not PAGE_RE.match(name):
            return err("Not found.", 404)
        try:
            r = requests.get(s.business_url + "/" + name, timeout=15)
        except requests.RequestException:
            return err("The business service is not running. Start it with start_all.py.", 502)
        resp = Response(r.content, r.status_code, content_type=r.headers.get("Content-Type", "text/html"))
        resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.errorhandler(413)
    def too_big(e):
        return err("That upload is too large (2 MB limit).", 413)

    return app


if __name__ == "__main__":
    st = Settings()
    create_app(st).run(host="127.0.0.1", port=st.gateway_port)

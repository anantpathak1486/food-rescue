"""
The Food Rescue Intelligence Network: Register and Login, run locally.

    pip install -r requirements.txt
    python app.py
    open http://127.0.0.1:5000

Follows the design documents: HTML/CSS/JS front end, Flask API, password hashing
with Werkzeug, login by an HttpOnly JWT cookie with CSRF protection, rate limits
on register and login, and one transaction that creates the users row together
with the businesses or ngos row.
"""
import os
import re
import secrets
import sys
from datetime import timedelta
from pathlib import Path

from flask import Flask, jsonify, redirect, request, send_from_directory
from flask_jwt_extended import (
    JWTManager, create_access_token, get_jwt, set_access_cookies,
    unset_jwt_cookies, verify_jwt_in_request,
)
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import func
from werkzeug.security import check_password_hash, generate_password_hash

from captcha import Captcha

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
INSTANCE_DIR = BASE_DIR / "instance"
INSTANCE_DIR.mkdir(exist_ok=True)

BUSINESS_TYPES = ["Restaurant", "Bakery", "Cafe", "Hotel or catering", "Grocery or supermarket", "Other"]
HOME_FOR_ROLE = {"BUSINESS": "/business", "NGO": "/ngo", "ADMIN": "/admin"}

db = SQLAlchemy()
limiter = Limiter(key_func=get_remote_address, default_limits=["300 per hour"], storage_uri="memory://")


# --------------------------------------------------------------------------
# Models (users, businesses, ngos from SDD Section 4)
# --------------------------------------------------------------------------
class User(db.Model):
    __tablename__ = "users"
    user_id = db.Column(db.Integer, primary_key=True)
    role = db.Column(db.String(10), nullable=False)            # BUSINESS / NGO / ADMIN
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(254), nullable=False, unique=True, index=True)
    phone = db.Column(db.String(20), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    account_status = db.Column(db.String(12), nullable=False, default="ACTIVE")
    created_at = db.Column(db.DateTime, server_default=func.now())   # UTC in the database


class Business(db.Model):
    __tablename__ = "businesses"
    business_id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.ForeignKey("users.user_id"), nullable=False, unique=True)
    business_name = db.Column(db.String(150), nullable=False)
    business_type = db.Column(db.String(40), nullable=False)
    address = db.Column(db.String(300), nullable=False)
    latitude = db.Column(db.Float)
    longitude = db.Column(db.Float)
    user = db.relationship("User", backref=db.backref("business", uselist=False))


class Ngo(db.Model):
    __tablename__ = "ngos"
    ngo_id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.ForeignKey("users.user_id"), nullable=False, unique=True)
    org_name = db.Column(db.String(150), nullable=False)
    address = db.Column(db.String(300), nullable=False)
    latitude = db.Column(db.Float)
    longitude = db.Column(db.Float)
    storage_capacity = db.Column(db.Numeric(10, 2), nullable=False)   # kilograms
    contact_person = db.Column(db.String(120), nullable=False)
    user = db.relationship("User", backref=db.backref("ngo", uselist=False))


# --------------------------------------------------------------------------
# Validation
# --------------------------------------------------------------------------
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")
PHONE_RE = re.compile(r"^\+?[0-9][0-9 ()\-]{8,18}[0-9]$")


def clean(value) -> str:
    return " ".join(str(value or "").split())


def password_problem(pw: str):
    if len(pw) < 8:
        return "Use at least 8 characters."
    if len(pw) > 128:
        return "Use 128 characters or fewer."
    if not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw):
        return "Include at least one letter and one number."
    return None


def validate_account_fields(d: dict) -> dict:
    """Step 1 fields, shared by register and the live email check."""
    errors = {}
    if d["role"] not in ("BUSINESS", "NGO"):
        errors["role"] = "Choose Food business or NGO / shelter."
    if len(d["full_name"]) < 2:
        errors["full_name"] = "Enter your full name."
    if not EMAIL_RE.match(d["email"]) or len(d["email"]) > 254:
        errors["email"] = "Enter a valid email address, like name@example.com."
    if not PHONE_RE.match(d["phone"]):
        errors["phone"] = "Enter a phone number with 10 to 15 digits."
    problem = password_problem(d["password"])
    if problem:
        errors["password"] = problem
    return errors


def validate_org_fields(d: dict) -> dict:
    """Step 2 fields, which depend on the role."""
    errors = {}
    if len(d["address"]) < 8:
        errors["address"] = "Enter the full street address, including the city."
    if d["role"] == "BUSINESS":
        if len(d["business_name"]) < 2:
            errors["business_name"] = "Enter the name of your business."
        if d["business_type"] not in BUSINESS_TYPES:
            errors["business_type"] = "Choose the type that fits best."
    elif d["role"] == "NGO":
        if len(d["org_name"]) < 2:
            errors["org_name"] = "Enter the name of your organisation."
        if len(d["contact_person"]) < 2:
            errors["contact_person"] = "Enter the name of the contact person."
        try:
            cap = float(d["storage_capacity"])
            if not (0 < cap <= 1_000_000):
                raise ValueError
        except (TypeError, ValueError):
            errors["storage_capacity"] = "Enter how many kilograms you can store, like 250."
    return errors


def geocode(address: str):
    """Address to (latitude, longitude). Best effort: returns (None, None) if it
    fails or GEOCODE=off, and the dashboard then asks the user to fix the address."""
    if os.getenv("GEOCODE", "on").lower() == "off":
        return None, None
    try:
        from geopy.geocoders import Nominatim
        place = Nominatim(user_agent="food-rescue-network-local", timeout=4).geocode(address)
        if place:
            return round(place.latitude, 6), round(place.longitude, 6)
    except Exception as exc:  # network down, rate limited, geopy missing
        app.logger.warning("Geocoding skipped: %s", exc)
    return None, None


# --------------------------------------------------------------------------
# App factory
# --------------------------------------------------------------------------
def load_secret() -> str:
    """Keep one secret across restarts so cookies stay valid. Not committed to Git."""
    if os.getenv("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    path = INSTANCE_DIR / "secret.key"
    if not path.exists():
        path.write_text(secrets.token_hex(32))
    return path.read_text().strip()


def create_app() -> Flask:
    application = Flask(__name__, static_folder=None)
    secret = load_secret()
    application.config.update(
        SQLALCHEMY_DATABASE_URI=os.getenv("DATABASE_URL", f"sqlite:///{INSTANCE_DIR / 'food_rescue.db'}"),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        JWT_SECRET_KEY=secret,
        JWT_TOKEN_LOCATION=["cookies"],
        JWT_COOKIE_SECURE=os.getenv("ENV") == "production",   # plain http is fine on localhost
        JWT_COOKIE_SAMESITE="Lax",
        JWT_COOKIE_CSRF_PROTECT=True,                          # double-submit CSRF token
        JWT_ACCESS_TOKEN_EXPIRES=timedelta(hours=8),
        MAX_CONTENT_LENGTH=64 * 1024,
    )
    db.init_app(application)
    JWTManager(application)
    limiter.init_app(application)
    application.captcha = Captcha(secret)
    with application.app_context():
        db.create_all()
    return application


app = create_app()


def error(message: str, status: int = 400, fields: dict | None = None):
    body = {"error": message}
    if fields:
        body["fields"] = fields
    return jsonify(body), status


def start_session(user: User):
    resp = jsonify(role=user.role, redirect=HOME_FOR_ROLE[user.role], name=user.full_name)
    token = create_access_token(identity=str(user.user_id), additional_claims={"role": user.role})
    set_access_cookies(resp, token)          # HttpOnly cookie + readable CSRF cookie
    return resp


def current_user():
    """The signed-in user from the cookie, or None."""
    try:
        verify_jwt_in_request(optional=True)
        claims = get_jwt()
    except Exception:
        return None
    if not claims:
        return None
    user = db.session.get(User, int(claims["sub"]))
    return user if user and user.account_status == "ACTIVE" else None


# --------------------------------------------------------------------------
# "I'm not a robot" endpoints
# --------------------------------------------------------------------------
@app.get("/api/captcha/challenge")
@limiter.limit("40 per minute")
def captcha_challenge():
    resp = jsonify(app.captcha.new_challenge())
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.post("/api/captcha/verify")
@limiter.limit("40 per minute")
def captcha_verify():
    data = request.get_json(silent=True) or {}
    proof, problem = app.captcha.check_answer(data.get("challenge", ""), data.get("answer", ""))
    if problem:
        fresh = app.captcha.new_challenge()          # a wrong answer always comes with a new picture
        return jsonify(error=problem, next=fresh), 400
    return jsonify(token=proof)


# --------------------------------------------------------------------------
# Auth endpoints
# --------------------------------------------------------------------------
@app.get("/api/auth/email-available")
@limiter.limit("30 per minute")
def email_available():
    email = clean(request.args.get("email")).lower()
    if not EMAIL_RE.match(email):
        return jsonify(available=None)
    taken = User.query.filter(func.lower(User.email) == email).first() is not None
    return jsonify(available=not taken)


@app.post("/api/auth/register")
@limiter.limit("10 per hour")
def register():
    data = request.get_json(silent=True) or {}

    if clean(data.get("website")):               # honeypot: real people never see this field
        return error("Registration could not be completed.", 400)

    d = {k: clean(data.get(k)) for k in (
        "role", "full_name", "email", "phone", "address", "business_name",
        "business_type", "org_name", "contact_person", "storage_capacity")}
    d["role"] = d["role"].upper()
    d["email"] = d["email"].lower()
    d["password"] = str(data.get("password") or "")      # never trimmed

    errors = validate_account_fields(d)
    errors.update(validate_org_fields(d))
    if errors:
        return error("Please fix the highlighted fields.", 400, errors)

    if User.query.filter(func.lower(User.email) == d["email"]).first():
        return error("That email is already registered.", 409,
                     {"email": "That email is already registered. Log in instead."})

    # The robot check is spent last, so a typo elsewhere does not waste it.
    if not app.captcha.spend_proof(data.get("captcha_token", "")):
        return error("Confirm that you are not a robot.", 400,
                     {"captcha": "Confirm that you are not a robot, then try again."})

    lat, lng = geocode(d["address"])
    try:
        user = User(role=d["role"], full_name=d["full_name"], email=d["email"], phone=d["phone"],
                    password_hash=generate_password_hash(d["password"]))
        db.session.add(user)
        db.session.flush()
        if d["role"] == "BUSINESS":
            db.session.add(Business(user_id=user.user_id, business_name=d["business_name"],
                                    business_type=d["business_type"], address=d["address"],
                                    latitude=lat, longitude=lng))
        else:
            db.session.add(Ngo(user_id=user.user_id, org_name=d["org_name"], address=d["address"],
                               latitude=lat, longitude=lng, storage_capacity=float(d["storage_capacity"]),
                               contact_person=d["contact_person"]))
        db.session.commit()                       # users row and profile row succeed or fail together
    except Exception:
        db.session.rollback()
        app.logger.exception("Registration failed")
        return error("Something went wrong on our side. Please try again.", 500)

    resp = start_session(user)
    resp.status_code = 201
    return resp


@app.post("/api/auth/login")
@limiter.limit("5 per minute")
def login():
    data = request.get_json(silent=True) or {}
    email = clean(data.get("email")).lower()
    password = str(data.get("password") or "")

    errs = {}
    if not EMAIL_RE.match(email):
        errs["email"] = "Enter the email you registered with."
    if not password:
        errs["password"] = "Enter your password."
    if errs:
        return error("Please fix the highlighted fields.", 400, errs)

    if not app.captcha.spend_proof(data.get("captcha_token", "")):
        return error("Confirm that you are not a robot.", 400,
                     {"captcha": "Confirm that you are not a robot, then try again."})

    user = User.query.filter(func.lower(User.email) == email).first()
    if not user or not check_password_hash(user.password_hash, password):
        return error("Wrong email or password.", 401)
    if user.account_status != "ACTIVE":           # said only after the password is right
        return error("This account has been deactivated. Contact an administrator.", 403)
    return start_session(user)


@app.post("/api/auth/logout")
def logout():
    resp = jsonify(ok=True)
    unset_jwt_cookies(resp)
    return resp


@app.get("/api/auth/me")
def me():
    user = current_user()
    if not user:
        return error("Not signed in.", 401)
    profile = {}
    if user.role == "BUSINESS" and user.business:
        b = user.business
        profile = {"name": b.business_name, "type": b.business_type, "address": b.address,
                   "has_location": b.latitude is not None}
    elif user.role == "NGO" and user.ngo:
        n = user.ngo
        profile = {"name": n.org_name, "address": n.address, "contact_person": n.contact_person,
                   "storage_capacity_kg": float(n.storage_capacity), "has_location": n.latitude is not None}
    return jsonify(role=user.role, full_name=user.full_name, email=user.email,
                   phone=user.phone, profile=profile)


@app.errorhandler(429)
def too_many(_):
    return error("Too many attempts. Wait a minute and try again.", 429)


@app.errorhandler(413)
def too_big(_):
    return error("That request was too large.", 413)


# --------------------------------------------------------------------------
# Pages
# --------------------------------------------------------------------------
def page(name: str):
    resp = send_from_directory(STATIC_DIR, name)
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.get("/")
def index():
    return redirect("/register")


@app.get("/register")
def register_page():
    user = current_user()
    return redirect(HOME_FOR_ROLE[user.role]) if user else page("register.html")


@app.get("/login")
def login_page():
    user = current_user()
    return redirect(HOME_FOR_ROLE[user.role]) if user else page("login.html")


def protected_home(role: str):
    user = current_user()
    if not user:
        return redirect(f"/login?next={request.path}")
    if user.role != role:                        # each role only sees its own home
        return redirect(HOME_FOR_ROLE[user.role])
    return page("dashboard.html")


@app.get("/business")
def business_home():
    return protected_home("BUSINESS")


@app.get("/ngo")
def ngo_home():
    return protected_home("NGO")


@app.get("/admin")
def admin_home():
    return protected_home("ADMIN")


@app.get("/static/<path:filename>")
def static_files(filename):
    return send_from_directory(STATIC_DIR, filename)


@app.get("/favicon.svg")
def favicon():
    return send_from_directory(STATIC_DIR, "favicon.svg")


# --------------------------------------------------------------------------
# Command line: python app.py create-admin you@example.com 'a-strong-password1'
# --------------------------------------------------------------------------
def create_admin(email: str, password: str):
    with app.app_context():
        if User.query.filter(func.lower(User.email) == email.lower()).first():
            sys.exit("That email already exists.")
        if password_problem(password):
            sys.exit(password_problem(password))
        db.session.add(User(role="ADMIN", full_name="Administrator", email=email.lower(),
                            phone="0000000000", password_hash=generate_password_hash(password)))
        db.session.commit()
        print(f"Administrator created: {email}")


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "create-admin":
        create_admin(sys.argv[2], sys.argv[3])
    else:
        port = int(os.getenv("PORT", "5000"))
        print(f"\n  Food Rescue Intelligence Network running at http://127.0.0.1:{port}\n")
        app.run(host="127.0.0.1", port=port, debug=os.getenv("FLASK_DEBUG") == "1")

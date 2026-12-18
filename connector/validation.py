"""Registration rules. Same rules as login-page js/store.js, enforced again here because the browser cannot be trusted."""
import re

BUSINESS_TYPES = ["Restaurant", "Bakery", "Cafe", "Hotel or catering", "Grocery or supermarket", "Other"]
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")
PHONE_RE = re.compile(r"^\+?[0-9][0-9 ()\-]{8,18}[0-9]$")
HHMM_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def clean(v):
    return re.sub(r"\s+", " ", str(v if v is not None else "").strip())


def password_problem(pw):
    if len(pw) < 8:
        return "Use at least 8 characters."
    if len(pw) > 128:
        return "Use 128 characters or fewer."
    if not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw):
        return "Include at least one letter and one number."
    return ""


def _coord(v, lo, hi):
    if v is None or v == "":
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if lo <= f <= hi else None


def normalise(body):
    """Return (clean_dict, field_errors)."""
    keys = ["role", "full_name", "email", "phone", "address", "business_name", "business_type",
            "org_name", "contact_person", "storage_capacity"]
    d = {k: clean(body.get(k)) for k in keys}
    d["role"] = d["role"].upper()
    d["email"] = d["email"].lower()
    d["password"] = str(body.get("password") or "")
    d["latitude"] = _coord(body.get("latitude"), -90, 90)
    d["longitude"] = _coord(body.get("longitude"), -180, 180)
    if d["latitude"] is None or d["longitude"] is None:
        d["latitude"] = d["longitude"] = None

    e = {}
    if d["role"] not in ("BUSINESS", "NGO"):
        e["role"] = "Choose Food business or NGO / shelter."
    if len(d["full_name"]) < 2:
        e["full_name"] = "Enter your full name."
    if not EMAIL_RE.match(d["email"]):
        e["email"] = "Enter a valid email address, like name@example.com."
    if not PHONE_RE.match(d["phone"]):
        e["phone"] = "Enter a phone number with 10 to 15 digits."
    if password_problem(d["password"]):
        e["password"] = password_problem(d["password"])
    if len(d["address"]) < 8:
        e["address"] = "Enter the full street address, including the city."
    if d["role"] == "BUSINESS":
        if len(d["business_name"]) < 2:
            e["business_name"] = "Enter the name of your business."
        if d["business_type"] not in BUSINESS_TYPES:
            e["business_type"] = "Choose the type that fits best."
    elif d["role"] == "NGO":
        if len(d["org_name"]) < 2:
            e["org_name"] = "Enter the name of your organisation."
        if len(d["contact_person"]) < 2:
            e["contact_person"] = "Enter the name of the contact person."
        try:
            cap = float(d["storage_capacity"])
        except ValueError:
            cap = 0
        if not (0 < cap <= 1_000_000):
            e["storage_capacity"] = "Enter how many kilograms you can store, like 250."
    return d, e

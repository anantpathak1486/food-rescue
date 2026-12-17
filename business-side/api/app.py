"""Flask API for Member 1: sales, inventory, demand/surplus predictions, and the data behind the 7 business pages.
Run:  python seed_db.py training_daily.csv   (once)   then   flask --app app run     -> open http://127.0.0.1:5000/
Login / role checks (Flask-JWT-Extended) are Member 3's job: add @jwt_required() and a role guard on each route.
"Today" in the demo data is the latest sales date (as_of), because the public datasets end in 2022."""
import os
from datetime import date, datetime, timedelta
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
from models import db, FoodItem, SalesRecord, Inventory, Prediction
import forecast_service as fs
import member2_stub as stub
from member2_stub import DonationOffer, Business

WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")


def create_app(db_url=None):
    app = Flask(__name__, static_folder=None)
    app.config["SQLALCHEMY_DATABASE_URI"] = db_url or os.environ.get("DATABASE_URL", "sqlite:///foodrescue.db")
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    CORS(app)                      # restrict to the Vercel site's address before deploying
    db.init_app(app)

    err = lambda msg, status=400: (jsonify({"error": msg}), status)

    def parse_date(s):
        try:
            return datetime.strptime(s, "%Y-%m-%d").date()
        except (TypeError, ValueError):
            raise fs.ForecastError("date must be in YYYY-MM-DD format.")

    def get_item(business_id, item_id):
        item = db.session.get(FoodItem, item_id) if item_id else None
        if not business_id or not item or item.business_id != business_id:
            raise fs.ForecastError("Unknown item for this business.", 404)
        return item

    def as_of(business_id):
        return db.session.query(db.func.max(SalesRecord.sale_date)).filter_by(business_id=business_id).scalar()

    @app.errorhandler(fs.ForecastError)
    def forecast_error(e):
        return err(str(e), e.status)

    # ---------- website (static pages) ----------
    @app.get("/")
    def home():
        return send_from_directory(WEB_DIR, "index.html")

    @app.get("/<path:name>")
    def pages(name):
        return send_from_directory(WEB_DIR, name)

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    # ---------- items, sales, inventory ----------
    @app.get("/api/items")
    def list_items():
        business_id = request.args.get("business_id", type=int)
        if not business_id:
            return err("business_id is required.")
        items = FoodItem.query.filter_by(business_id=business_id).order_by(FoodItem.name).all()
        return jsonify([{"id": i.id, "name": i.name, "unit_price": i.unit_price,
                         "forecastable": i.name in fs.load_model()["item_codes"]} for i in items])

    def save_sale(d):
        """Validate and upsert one sale row. Returns an error string or None."""
        for k in ("business_id", "food_item_id", "sale_date", "quantity_sold"):
            if d.get(k) is None:
                return f"{k} is required."
        q = d["quantity_sold"]
        if isinstance(q, bool) or not isinstance(q, int) or q < 0:
            return "quantity_sold must be a whole number, 0 or more."
        try:
            sale_date = parse_date(d["sale_date"])
        except fs.ForecastError as e:
            return str(e)
        if sale_date > date.today():
            return "sale_date cannot be in the future."
        item = db.session.get(FoodItem, d["food_item_id"])
        if not item or item.business_id != d["business_id"]:
            return "Unknown item for this business."
        rec = SalesRecord.query.filter_by(food_item_id=item.id, sale_date=sale_date).first()
        if rec:                                    # same item and day: update instead of duplicating
            rec.quantity_sold = q
        else:
            db.session.add(SalesRecord(business_id=item.business_id, food_item_id=item.id, sale_date=sale_date,
                                       quantity_sold=q, unit_price=d.get("unit_price", item.unit_price)))
        return None

    @app.post("/api/sales")
    def add_sale():
        e = save_sale(request.get_json(silent=True) or {})
        if e:
            return err(e, 404 if e.startswith("Unknown") else 400)
        db.session.commit()
        return jsonify({"status": "saved"}), 201

    @app.post("/api/sales/bulk")
    def add_sales_bulk():
        """Body: {business_id, rows:[{item, date, quantity}]}. Valid rows are saved; bad rows are reported with their row number."""
        d = request.get_json(silent=True) or {}
        business_id, rows = d.get("business_id"), d.get("rows")
        if not business_id or not isinstance(rows, list) or not rows:
            return err("business_id and a non-empty rows list are required.")
        if len(rows) > 5000:
            return err("Upload at most 5000 rows at a time.")
        by_name = {i.name.lower(): i for i in FoodItem.query.filter_by(business_id=business_id)}
        saved, errors = 0, []
        for n, r in enumerate(rows, start=1):
            item = by_name.get(str(r.get("item", "")).strip().lower())
            if not item:
                errors.append({"row": n, "error": f"Unknown item '{r.get('item')}'."}); continue
            e = save_sale({"business_id": business_id, "food_item_id": item.id, "sale_date": r.get("date"),
                           "quantity_sold": r.get("quantity")})
            if e:
                errors.append({"row": n, "error": e})
            else:
                saved += 1
        db.session.commit()
        return jsonify({"saved": saved, "rejected": len(errors), "errors": errors[:50]})

    @app.post("/api/inventory")
    def set_inventory():
        d = request.get_json(silent=True) or {}
        for k in ("business_id", "food_item_id", "stock_date", "quantity_available"):
            if d.get(k) is None:
                return err(f"{k} is required.")
        q = d["quantity_available"]
        if isinstance(q, bool) or not isinstance(q, int) or q < 0:
            return err("quantity_available must be a whole number, 0 or more.")
        stock_date = parse_date(d["stock_date"])
        item = get_item(d["business_id"], d["food_item_id"])
        rec = Inventory.query.filter_by(food_item_id=item.id, stock_date=stock_date).first()
        if rec:
            rec.quantity_available = q
        else:
            db.session.add(Inventory(business_id=item.business_id, food_item_id=item.id, stock_date=stock_date, quantity_available=q))
        db.session.commit()
        return jsonify({"status": "saved"}), 201

    @app.get("/api/history")
    def history():
        """Daily sold / stocked / leftover for one item, newest first (Sales & Inventory page)."""
        business_id, days = request.args.get("business_id", type=int), min(request.args.get("days", 30, type=int), 120)
        item = get_item(business_id, request.args.get("item_id", type=int))
        end = as_of(business_id)
        if not end:
            return jsonify({"item": item.name, "as_of": None, "rows": []})
        start = end - timedelta(days=days - 1)
        sales = {r.sale_date: r.quantity_sold for r in SalesRecord.query.filter(
            SalesRecord.food_item_id == item.id, SalesRecord.sale_date >= start)}
        inv = {r.stock_date: r for r in Inventory.query.filter(Inventory.food_item_id == item.id, Inventory.stock_date >= start)}
        rows = []
        for k in range(days):
            dd = end - timedelta(days=k)
            i = inv.get(dd)
            rows.append({"date": str(dd), "sold": sales.get(dd), "stocked": i.quantity_available if i else None,
                         "leftover": i.quantity_leftover if i else None})
        return jsonify({"item": item.name, "as_of": str(end), "rows": rows})

    # ---------- predictions ----------
    @app.get("/api/predictions/surplus")
    def predicted_surplus():
        """GET ?business_id=1&item_id=7&date=2022-10-03[&stock=120]  (stock optional: saved stock for that day is used)."""
        business_id = request.args.get("business_id", type=int)
        target = parse_date(request.args.get("date"))
        item = get_item(business_id, request.args.get("item_id", type=int))
        stock = request.args.get("stock", type=int)
        if request.args.get("stock") is not None and (stock is None or stock < 0):
            return err("stock must be a whole number, 0 or more.")
        if stock is None:
            inv = Inventory.query.filter_by(food_item_id=item.id, stock_date=target).first()
            stock = inv.quantity_available if inv else None
        demand = fs.predict_demand(item, target)
        raw, offer = fs.surplus(demand, stock)
        bundle = fs.load_model()
        pred = Prediction(business_id=business_id, food_item_id=item.id, target_date=target, predicted_demand=round(demand, 1),
                          quantity_available=stock, predicted_surplus=raw, suggested_offer_quantity=offer, model_version=bundle["version"])
        db.session.add(pred); db.session.commit()
        return jsonify({"prediction_id": pred.id, "item": item.name, "date": str(target), "predicted_demand": round(demand, 1),
                        "quantity_available": stock, "predicted_surplus": raw, "suggested_offer_quantity": offer,
                        "model_version": bundle["version"],
                        "note": "Estimate from a statistical model, not a guarantee. Suggested offer keeps a 10% buffer above predicted demand."
                                if stock is not None else "No stock given or saved for this date, so surplus cannot be calculated."})

    @app.get("/api/predictions/week")
    def week_forecast():
        """Past 28 days of sales plus the model's forecast for each of the 7 days after the latest sales date."""
        business_id = request.args.get("business_id", type=int)
        item = get_item(business_id, request.args.get("item_id", type=int))
        last = db.session.query(db.func.max(SalesRecord.sale_date)).filter_by(food_item_id=item.id).scalar()
        if not last:
            raise fs.ForecastError("This item has no sales history.", 422)
        hist = fs._history(item, last, days=27)
        n_days_with_sales = int((hist > 0).sum())
        forecast = [{"date": str(last + timedelta(days=k)),
                     "weekday": (last + timedelta(days=k)).strftime("%a"),
                     "predicted_demand": round(fs.predict_demand(item, last + timedelta(days=k)), 1)} for k in range(1, fs.HORIZON_DAYS + 1)]
        warnings = []
        if n_days_with_sales < 14:
            warnings.append(f"Only {n_days_with_sales} of the last 28 days have sales, so this forecast may be unreliable.")
        b = fs.load_model()
        return jsonify({"item": item.name, "as_of": str(last), "history": [{"date": str(k), "quantity": float(v)} for k, v in hist.items()],
                        "forecast": forecast, "model_version": b["version"], "trained_through": b["trained_through"],
                        "generated_at": datetime.utcnow().isoformat(timespec="seconds") + "Z", "warnings": warnings})

    @app.get("/api/predictions/surplus-all")
    def surplus_all():
        """Every forecastable item for one date, using the stock saved for that day (nothing is stored)."""
        business_id = request.args.get("business_id", type=int)
        target = parse_date(request.args.get("date"))
        if not business_id:
            return err("business_id is required.")
        out = []
        for item in FoodItem.query.filter_by(business_id=business_id).order_by(FoodItem.name):
            row = {"item_id": item.id, "item": item.name}
            inv = Inventory.query.filter_by(food_item_id=item.id, stock_date=target).first()
            row["quantity_available"] = inv.quantity_available if inv else None
            try:
                dem = fs.predict_demand(item, target)
                raw, offer = fs.surplus(dem, row["quantity_available"])
                row.update(predicted_demand=round(dem, 1), predicted_surplus=raw, suggested_offer_quantity=offer)
            except fs.ForecastError as e:
                row["error"] = str(e)
            out.append(row)
        return jsonify({"date": str(target), "rows": out})

    # ---------- offers (publish from predicted surplus) ----------
    @app.post("/api/offers")
    def publish_offer():
        d = request.get_json(silent=True) or {}
        business_id = d.get("business_id")
        item = get_item(business_id, d.get("food_item_id"))
        target, q = parse_date(d.get("date")), d.get("quantity")
        if isinstance(q, bool) or not isinstance(q, int) or q <= 0:
            return err("quantity must be a whole number greater than 0.")
        inv = Inventory.query.filter_by(food_item_id=item.id, stock_date=target).first()
        if not inv:
            return err("Enter the stock for this item and date before publishing an offer.", 422)
        if q > inv.quantity_available:
            return err(f"You cannot offer more than the stock you have ({inv.quantity_available}).", 422)
        s, e = d.get("pickup_start"), d.get("pickup_end")
        if not (isinstance(s, str) and isinstance(e, str) and len(s) == 5 and len(e) == 5 and s < e):
            return err("Pickup window must be HH:MM and the start must be before the end.")
        if DonationOffer.query.filter_by(food_item_id=item.id, offer_date=target, status="available").first():
            return err("An active offer for this item and date already exists. Cancel it first.", 409)
        demand = fs.predict_demand(item, target)
        raw, sug = fs.surplus(demand, inv.quantity_available)
        pred = Prediction(business_id=business_id, food_item_id=item.id, target_date=target, predicted_demand=round(demand, 1),
                          quantity_available=inv.quantity_available, predicted_surplus=raw, suggested_offer_quantity=sug,
                          model_version=fs.load_model()["version"])
        db.session.add(pred); db.session.flush()
        o = DonationOffer(business_id=business_id, food_item_id=item.id, prediction_id=pred.id, offer_date=target,
                          quantity_offered=q, pickup_start=s, pickup_end=e)
        db.session.add(o); db.session.commit()
        return jsonify(stub.offer_json(o)), 201

    # ---------- overview ----------
    @app.get("/api/business/overview")
    def overview():
        business_id = request.args.get("business_id", type=int)
        if not business_id:
            return err("business_id is required.")
        end = as_of(business_id)
        if not end:
            return jsonify({"as_of": None, "kpis": {}, "daily_totals": [], "tomorrow": []})
        start = end - timedelta(days=29)
        tot = dict(db.session.query(SalesRecord.sale_date, db.func.sum(SalesRecord.quantity_sold))
                   .filter(SalesRecord.business_id == business_id, SalesRecord.sale_date >= start)
                   .group_by(SalesRecord.sale_date).all())
        daily = [{"date": str(start + timedelta(days=k)), "quantity": int(tot.get(start + timedelta(days=k), 0))} for k in range(30)]
        tomorrow_date = end + timedelta(days=1)
        rows, total_surplus = [], 0.0
        for item in FoodItem.query.filter_by(business_id=business_id):
            try:
                dem = fs.predict_demand(item, tomorrow_date)
            except fs.ForecastError:
                continue
            inv = Inventory.query.filter_by(food_item_id=item.id, stock_date=tomorrow_date).first()
            raw, sug = fs.surplus(dem, inv.quantity_available if inv else None)
            total_surplus += raw or 0
            rows.append({"item": item.name, "predicted_demand": round(dem, 1), "quantity_available": inv.quantity_available if inv else None,
                         "predicted_surplus": raw})
        rows.sort(key=lambda r: -r["predicted_demand"])
        open_offers = DonationOffer.query.filter_by(business_id=business_id, status="available").count()
        return jsonify({"as_of": str(end), "tomorrow_date": str(tomorrow_date),
                        "kpis": {"items_tracked": FoodItem.query.filter_by(business_id=business_id).count(),
                                 "sold_last_7_days": sum(x["quantity"] for x in daily[-7:]),
                                 "sold_previous_7_days": sum(x["quantity"] for x in daily[-14:-7]),
                                 "predicted_surplus_tomorrow": round(total_surplus, 1), "open_offers": open_offers},
                        "daily_totals": daily, "tomorrow": rows[:8]})

    stub.register(app)
    return app


if __name__ == "__main__":
    create_app().run(debug=True)

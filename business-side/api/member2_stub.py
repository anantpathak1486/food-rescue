"""TEMPORARY stand-ins so Member 1's pages work end-to-end before the other members' parts exist.
  * Business            -> belongs to Member 3 (businesses table, created at registration)
  * DonationOffer       -> belongs to Member 2 (donation_offers, reservations, pickups)
  * /api/reports/impact -> belongs to Member 3 (reports)
When their versions are ready, delete this file and point the pages at the real endpoints
(the field names used here follow the SDD wording, so the pages should need no changes).
"""
from datetime import datetime
from flask import jsonify, request
from models import db, FoodItem, Prediction


class Business(db.Model):
    __tablename__ = "businesses"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    business_type = db.Column(db.String(60))
    address = db.Column(db.String(255))
    phone = db.Column(db.String(20))
    latitude = db.Column(db.Float)
    longitude = db.Column(db.Float)
    pickup_start = db.Column(db.String(5), default="18:00")     # HH:MM
    pickup_end = db.Column(db.String(5), default="20:00")


class DonationOffer(db.Model):
    __tablename__ = "donation_offers"
    id = db.Column(db.Integer, primary_key=True)
    business_id = db.Column(db.Integer, nullable=False, index=True)
    food_item_id = db.Column(db.Integer, db.ForeignKey("food_items.id"), nullable=False)
    prediction_id = db.Column(db.Integer, db.ForeignKey("predictions.id"))
    offer_date = db.Column(db.Date, nullable=False)
    quantity_offered = db.Column(db.Integer, nullable=False)
    quantity_reserved = db.Column(db.Integer, nullable=False, default=0)
    pickup_start = db.Column(db.String(5), nullable=False)
    pickup_end = db.Column(db.String(5), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="available")  # available|reserved|collected|expired|cancelled
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    __table_args__ = (db.CheckConstraint("quantity_offered > 0", name="ck_offer_qty_pos"),
                      db.CheckConstraint("quantity_reserved <= quantity_offered", name="ck_reserved_le_offered"))


def offer_json(o):
    item = db.session.get(FoodItem, o.food_item_id)
    return {"id": o.id, "item": item.name if item else None, "offer_date": str(o.offer_date),
            "quantity_offered": o.quantity_offered, "quantity_reserved": o.quantity_reserved,
            "pickup_start": o.pickup_start, "pickup_end": o.pickup_end, "status": o.status,
            "prediction_id": o.prediction_id}


def register(app):
    @app.get("/api/business/profile")
    def get_profile():
        b = db.session.get(Business, request.args.get("business_id", type=int) or 0)
        if not b:
            return jsonify({"error": "Business not found."}), 404
        return jsonify({c.name: getattr(b, c.name) for c in Business.__table__.columns})

    @app.put("/api/business/profile")
    def put_profile():
        d = request.get_json(silent=True) or {}
        b = db.session.get(Business, d.get("business_id") or 0)
        if not b:
            return jsonify({"error": "Business not found."}), 404
        name = (d.get("name") or "").strip()
        if not name:
            return jsonify({"error": "Business name is required."}), 400
        phone = (d.get("phone") or "").strip()
        if phone and not phone.replace("+", "").replace(" ", "").replace("-", "").isdigit():
            return jsonify({"error": "Phone may contain only digits, spaces, + and -."}), 400
        s, e = d.get("pickup_start", b.pickup_start), d.get("pickup_end", b.pickup_end)
        if not (len(s) == 5 and len(e) == 5 and s < e):
            return jsonify({"error": "Pickup window must be HH:MM and the start must be before the end."}), 400
        b.name, b.phone, b.pickup_start, b.pickup_end = name, phone, s, e
        b.business_type = (d.get("business_type") or "").strip() or b.business_type
        b.address = (d.get("address") or "").strip() or b.address      # coordinates are re-geocoded at registration (Member 3)
        db.session.commit()
        return jsonify({"status": "saved"})

    @app.get("/api/offers")
    def list_offers():
        bid = request.args.get("business_id", type=int)
        if not bid:
            return jsonify({"error": "business_id is required."}), 400
        rows = DonationOffer.query.filter_by(business_id=bid).order_by(DonationOffer.offer_date.desc(), DonationOffer.id.desc()).all()
        return jsonify([offer_json(o) for o in rows])

    @app.post("/api/offers/<int:offer_id>/cancel")
    def cancel_offer(offer_id):
        o = db.session.get(DonationOffer, offer_id)
        if not o:
            return jsonify({"error": "Offer not found."}), 404
        if o.quantity_reserved > 0 or o.status != "available":
            return jsonify({"error": "Only offers with no reservations can be cancelled."}), 409
        o.status = "cancelled"
        db.session.commit()
        return jsonify({"status": "cancelled"})

    @app.get("/api/pickups")
    def list_pickups():
        # Member 2 owns reservations and pickups. Until their endpoint exists this returns an empty list.
        return jsonify([])

    @app.get("/api/reports/impact")
    def impact():
        offers = DonationOffer.query.all()
        collected = sum(o.quantity_reserved for o in offers if o.status == "collected")
        offered = sum(o.quantity_offered for o in offers if o.status != "cancelled")
        return jsonify({"items_offered": offered, "items_collected": collected, "offers": len(offers)})

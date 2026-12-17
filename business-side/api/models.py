"""Member 1 tables: food_items, sales_records, inventory, predictions.
business_id is a plain integer for now; Member 3 adds the ForeignKey to businesses.id once that table exists."""
from datetime import datetime
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class FoodItem(db.Model):
    __tablename__ = "food_items"
    id = db.Column(db.Integer, primary_key=True)
    business_id = db.Column(db.Integer, nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    category = db.Column(db.String(60))
    unit_price = db.Column(db.Float)
    unit = db.Column(db.String(20), default="piece")
    __table_args__ = (db.UniqueConstraint("business_id", "name", name="uq_item_per_business"),)


class SalesRecord(db.Model):
    __tablename__ = "sales_records"
    id = db.Column(db.Integer, primary_key=True)
    business_id = db.Column(db.Integer, nullable=False, index=True)
    food_item_id = db.Column(db.Integer, db.ForeignKey("food_items.id"), nullable=False, index=True)
    sale_date = db.Column(db.Date, nullable=False, index=True)
    quantity_sold = db.Column(db.Integer, nullable=False)
    unit_price = db.Column(db.Float)
    __table_args__ = (db.UniqueConstraint("food_item_id", "sale_date", name="uq_sale_per_item_day"),
                      db.CheckConstraint("quantity_sold >= 0", name="ck_sold_nonneg"))


class Inventory(db.Model):
    __tablename__ = "inventory"
    id = db.Column(db.Integer, primary_key=True)
    business_id = db.Column(db.Integer, nullable=False, index=True)
    food_item_id = db.Column(db.Integer, db.ForeignKey("food_items.id"), nullable=False, index=True)
    stock_date = db.Column(db.Date, nullable=False, index=True)
    quantity_available = db.Column(db.Integer, nullable=False)   # produced / stocked for that day
    quantity_leftover = db.Column(db.Integer)                    # known after closing; null for future days
    __table_args__ = (db.UniqueConstraint("food_item_id", "stock_date", name="uq_stock_per_item_day"),
                      db.CheckConstraint("quantity_available >= 0", name="ck_stock_nonneg"))


class Prediction(db.Model):
    __tablename__ = "predictions"
    id = db.Column(db.Integer, primary_key=True)
    business_id = db.Column(db.Integer, nullable=False, index=True)
    food_item_id = db.Column(db.Integer, db.ForeignKey("food_items.id"), nullable=False, index=True)
    target_date = db.Column(db.Date, nullable=False, index=True)
    predicted_demand = db.Column(db.Float, nullable=False)
    quantity_available = db.Column(db.Integer)
    predicted_surplus = db.Column(db.Float)
    suggested_offer_quantity = db.Column(db.Integer)
    model_version = db.Column(db.String(40), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

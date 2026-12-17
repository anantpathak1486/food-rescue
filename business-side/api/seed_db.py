"""Create tables and fill them for a demo business from training_daily.csv.
Inventory is SIMULATED (no public dataset records leftover stock): each day the business bakes about
115% of its average sales from 7-13 days earlier, with some random variation. State this in your report.
Usage: python seed_db.py training_daily.csv
"""
import sys
import numpy as np
import pandas as pd
import joblib
from app import create_app
from models import db, FoodItem, SalesRecord, Inventory
from member2_stub import Business

csv = sys.argv[1] if len(sys.argv) > 1 else "training_daily.csv"
BUSINESS_ID = 1
SIM_DAYS = 120

d = pd.read_csv(csv, parse_dates=["date"])
d = d[d.source == "french_bakery"]
items = joblib.load("demand_model.joblib")["item_codes"].keys()
d = d[d["item"].isin(items)]

app = create_app()
with app.app_context():
    db.drop_all(); db.create_all()
    # Made-up demo business (not a real shop). Coordinates are in Koramangala, Bangalore, for distance matching demos.
    db.session.add(Business(id=BUSINESS_ID, name="Demo Bakery (sample data)", business_type="Bakery",
                            address="80 Feet Road, Koramangala, Bengaluru", phone="+91 80 0000 0000",
                            latitude=12.9352, longitude=77.6245, pickup_start="18:00", pickup_end="20:00"))
    rng = np.random.default_rng(42)
    for name, g in d.groupby("item"):
        item = FoodItem(business_id=BUSINESS_ID, name=name, unit_price=float(g.unit_price.median()))
        db.session.add(item); db.session.flush()
        s = g.sort_values("date").set_index("date").quantity
        db.session.bulk_save_objects([SalesRecord(business_id=BUSINESS_ID, food_item_id=item.id, sale_date=dt.date(),
                                                  quantity_sold=int(q), unit_price=item.unit_price) for dt, q in s.items()])
        prev = s.shift(7).rolling(7).mean()
        for dt in s.index[-SIM_DAYS:]:
            base = prev.get(dt)
            if pd.isna(base):
                continue
            stock = max(int(round(base * 1.15 * rng.normal(1.0, 0.10))), 0)
            db.session.add(Inventory(business_id=BUSINESS_ID, food_item_id=item.id, stock_date=dt.date(),
                                     quantity_available=stock, quantity_leftover=max(stock - int(s[dt]), 0)))
    db.session.commit()
    print("Items:", FoodItem.query.count(), "| sales rows:", SalesRecord.query.count(), "| inventory rows:", Inventory.query.count())

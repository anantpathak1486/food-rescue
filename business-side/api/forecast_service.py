"""Loads the saved model and produces demand and surplus predictions. No training happens here."""
from datetime import date, timedelta
import joblib
import numpy as np
import pandas as pd
from models import db, FoodItem, SalesRecord

HORIZON_DAYS = 7          # lag features use data >= 7 days old, so forecasts reach at most 7 days past the last sales date
SAFETY_MARGIN = 0.10      # keep 10% above predicted demand before suggesting a donation

_bundle = None


def load_model(path="demand_model.joblib"):
    global _bundle
    if _bundle is None:
        _bundle = joblib.load(path)
    return _bundle


class ForecastError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def _history(item: FoodItem, end: date, days: int = 45) -> pd.Series:
    """Daily quantities for the item, zero-filled, from end-days to end."""
    start = end - timedelta(days=days)
    rows = (SalesRecord.query.filter(SalesRecord.food_item_id == item.id,
                                     SalesRecord.sale_date >= start, SalesRecord.sale_date <= end).all())
    s = pd.Series({r.sale_date: r.quantity_sold for r in rows}, dtype=float)
    idx = pd.date_range(start, end, freq="D").date
    return s.reindex(idx).fillna(0.0)


def predict_demand(item: FoodItem, target: date) -> float:
    b = load_model()
    if item.name not in b["item_codes"]:
        raise ForecastError(f"No trained model for item '{item.name}'. Trained items: {sorted(b['item_codes'])}", 422)

    last_sale = db.session.query(db.func.max(SalesRecord.sale_date)).filter_by(food_item_id=item.id).scalar()
    if last_sale is None:
        raise ForecastError("This item has no sales history.", 422)
    needed = target - timedelta(days=7)
    if last_sale < needed:
        raise ForecastError(f"Sales are needed up to {needed} to forecast {target}; latest sale record is {last_sale}. "
                            f"Forecasts reach at most {HORIZON_DAYS} days past the latest sales.", 422)

    h = _history(item, target - timedelta(days=7), days=34)         # D-41 .. D-7
    get = lambda k: float(h.get(target - timedelta(days=k), 0.0))
    last7 = [get(k) for k in range(7, 14)]
    last28 = [get(k) for k in range(7, 35)]
    row = {"weekday": target.weekday(), "is_weekend": int(target.weekday() >= 5), "month": target.month,
           "day_of_month": target.day, "item_code": b["item_codes"][item.name],
           "lag_7": get(7), "lag_14": get(14), "lag_21": get(21), "lag_28": get(28),
           "roll7": float(np.mean(last7)), "roll28": float(np.mean(last28))}
    X = pd.DataFrame([row])[b["features"]]
    return float(max(b["model"].predict(X)[0], 0.0))


def surplus(predicted: float, available: int | None):
    """predicted_surplus = stock - predicted demand (never below zero).
    suggested_offer = stock - demand*(1+margin), rounded down: leaves a buffer so the business doesn't sell out."""
    if available is None:
        return None, None
    raw = max(available - predicted, 0.0)
    offer = int(max(np.floor(available - predicted * (1 + SAFETY_MARGIN)), 0))
    return round(raw, 1), offer

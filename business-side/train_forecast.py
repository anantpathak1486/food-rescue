"""
Forecast daily demand per item. Compares baselines with LightGBM on a time-based split.
Usage: python train_forecast.py training_features.csv [--source french_bakery] [--top 12] [--test-days 60]
Requires: pip install pandas numpy lightgbm scikit-learn joblib
Forecast horizon: 7 days ahead (all lag features use data at least 7 days old, so no leakage).
"""
import argparse, joblib
import numpy as np, pandas as pd
import lightgbm as lgb

ap = argparse.ArgumentParser()
ap.add_argument("csv"); ap.add_argument("--source", default="french_bakery")
ap.add_argument("--top", type=int, default=12); ap.add_argument("--test-days", type=int, default=60)
a = ap.parse_args()

d = pd.read_csv(a.csv, parse_dates=["date"])
d = d[d.source == a.source].sort_values(["item", "date"]).copy()
top = d.groupby("item").quantity.sum().nlargest(a.top).index
d = d[d["item"].isin(top)].copy()

# ---- lag features (all >= 7 days old) ----
g = d.groupby("item").quantity
for k in (7, 14, 21, 28):
    d[f"lag_{k}"] = g.shift(k)
d["roll7"] = g.transform(lambda s: s.shift(7).rolling(7).mean())
d["roll28"] = g.transform(lambda s: s.shift(7).rolling(28).mean())
d["item_code"] = d["item"].astype("category").cat.codes
d = d.dropna(subset=["lag_28", "roll28"])

CAL = ["weekday", "is_weekend", "month", "day_of_month", "item_code"]
LAGS = ["lag_7", "lag_14", "lag_21", "lag_28", "roll7", "roll28"]
LOCAL = ["is_holiday", "is_festival", "day_before_holiday", "day_after_holiday",
         "temp_max", "temp_min", "rain_mm", "is_rainy"]

cut = d.date.max() - pd.Timedelta(days=a.test_days)
tr, te = d[d.date <= cut - pd.Timedelta(days=7)], d[d.date > cut]   # 7-day gap between train and test
print(f"train {tr.date.min().date()}..{tr.date.max().date()} ({len(tr)} rows) | "
      f"test {te.date.min().date()}..{te.date.max().date()} ({len(te)} rows)")

def metrics(y, p):
    y, p = np.asarray(y, float), np.asarray(p, float)
    nz = y > 0
    return {"MAE": np.mean(np.abs(y - p)), "RMSE": np.sqrt(np.mean((y - p) ** 2)),
            "MAPE%": np.mean(np.abs((y - p)[nz] / y[nz])) * 100,           # only days with sales > 0
            "WAPE%": np.sum(np.abs(y - p)) / np.sum(y) * 100}

rows = {"Baseline: same weekday last week": metrics(te.quantity, te.lag_7),
        "Baseline: 7-day average": metrics(te.quantity, te.roll7)}

vcut = tr.date.max() - pd.Timedelta(days=45)
fit_tr, val = tr[tr.date <= vcut - pd.Timedelta(days=7)], tr[tr.date > vcut]   # validation taken from the END OF TRAINING, never the test set

def fit(feats, name):
    m = lgb.LGBMRegressor(n_estimators=600, learning_rate=0.03, num_leaves=31, min_child_samples=20,
                          subsample=0.8, subsample_freq=1, colsample_bytree=0.8, random_state=42, verbose=-1)
    m.fit(fit_tr[feats], fit_tr.quantity, eval_set=[(val[feats], val.quantity)],
          callbacks=[lgb.early_stopping(50, verbose=False)])
    p = np.clip(m.predict(te[feats]), 0, None)
    rows[name] = metrics(te.quantity, p)
    return m, p

m_cal, _ = fit(CAL + LAGS, "LightGBM: calendar + lags")      # this one is deployed: needs no future weather
m, p = fit(CAL + LAGS + LOCAL, "LightGBM: + holidays & weather")

res = pd.DataFrame(rows).T.round(2)
print("\nOverall (all items, test period):\n", res)

te = te.assign(pred=p)
per = te.groupby("item").apply(lambda x: pd.Series({
    "mean_sales": x.quantity.mean(), "MAE_model": (x.quantity - x.pred).abs().mean(),
    "MAE_naive7": (x.quantity - x.lag_7).abs().mean()})).round(2)
per["better_than_baseline"] = per.MAE_model < per.MAE_naive7
print("\nPer item:\n", per)

imp = pd.Series(m.feature_importances_, index=CAL + LAGS + LOCAL).sort_values(ascending=False)
print("\nTop features:\n", imp.head(8))

res.to_csv("model_comparison.csv"); per.to_csv("per_item_results.csv")
te[["date", "item", "quantity", "pred"]].to_csv("test_predictions.csv", index=False)
item_codes = {name: int(c) for c, name in enumerate(d["item"].astype("category").cat.categories)}
joblib.dump({"model": m_cal, "features": CAL + LAGS, "item_codes": item_codes,
             "trained_through": str(tr.date.max().date()), "version": "lgbm_cal_lags_v1"}, "demand_model.joblib")
print("\nSaved model_comparison.csv, per_item_results.csv, test_predictions.csv, demand_model.joblib")

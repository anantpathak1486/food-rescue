"""Time-aware (rolling-origin) validation: three expanding-window folds, each tested on the next 30 days.
Shows whether the model's advantage over the baseline holds across different periods, not just one 60-day window.
Usage: python rolling_validation.py training_features.csv [--source french_bakery] [--top 12] [--fold-days 30] [--folds 3]
"""
import argparse
import numpy as np, pandas as pd, lightgbm as lgb

ap = argparse.ArgumentParser(); ap.add_argument("csv"); ap.add_argument("--source", default="french_bakery")
ap.add_argument("--top", type=int, default=12); ap.add_argument("--fold-days", type=int, default=30); ap.add_argument("--folds", type=int, default=3)
a = ap.parse_args()

d = pd.read_csv(a.csv, parse_dates=["date"]); d = d[d.source == a.source].sort_values(["item", "date"]).copy()
d = d[d["item"].isin(d.groupby("item").quantity.sum().nlargest(a.top).index)].copy()
g = d.groupby("item").quantity
for k in (7, 14, 21, 28): d[f"lag_{k}"] = g.shift(k)
d["roll7"] = g.transform(lambda s: s.shift(7).rolling(7).mean()); d["roll28"] = g.transform(lambda s: s.shift(7).rolling(28).mean())
d["item_code"] = d["item"].astype("category").cat.codes; d = d.dropna(subset=["lag_28", "roll28"])
F = ["weekday", "is_weekend", "month", "day_of_month", "item_code", "lag_7", "lag_14", "lag_21", "lag_28", "roll7", "roll28"]

rows, end = [], d.date.max()
for k in range(a.folds, 0, -1):
    t1 = end - pd.Timedelta(days=(k - 1) * a.fold_days); t0 = t1 - pd.Timedelta(days=a.fold_days)
    tr, te = d[d.date <= t0 - pd.Timedelta(days=7)], d[(d.date > t0) & (d.date <= t1)]   # 7-day gap, no leakage
    m = lgb.LGBMRegressor(n_estimators=300, learning_rate=0.03, num_leaves=31, subsample=0.8, subsample_freq=1,
                          colsample_bytree=0.8, random_state=42, verbose=-1).fit(tr[F], tr.quantity)
    p = np.clip(m.predict(te[F]), 0, None); y = te.quantity.values
    mae = lambda q: np.mean(np.abs(y - q)); wape = lambda q: np.abs(y - q).sum() / y.sum() * 100
    rows.append({"test_period": f"{te.date.min().date()}..{te.date.max().date()}", "train_rows": len(tr),
                 "MAE_baseline": mae(te.lag_7), "MAE_model": mae(p), "WAPE%_baseline": wape(te.lag_7), "WAPE%_model": wape(p)})
r = pd.DataFrame(rows).round(2); r["model_better"] = r.MAE_model < r.MAE_baseline
print(r.to_string(index=False)); r.to_csv("rolling_validation.csv", index=False)
print(f"\nMean MAE: baseline {r.MAE_baseline.mean():.2f}, model {r.MAE_model.mean():.2f}. Saved rolling_validation.csv")

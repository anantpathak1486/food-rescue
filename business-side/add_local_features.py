"""
Add Bangalore weather and Indian/Karnataka holiday features to a daily sales table.

Input : a CSV with at least a `date` column (one row per date or per date+item).
Output: the same rows with extra feature columns.

Usage:
    python add_local_features.py daily_sales.csv daily_sales_features.csv

Requires: pip install pandas requests holidays
Weather comes from the free Open-Meteo archive API (no key needed).
Run this on your own computer: it needs internet access to open-meteo.com.
"""
import sys
import pandas as pd
import requests
import holidays

BANGALORE_LAT, BANGALORE_LON = 12.9716, 77.5946

# Festivals that usually change food demand (matched by substring on holiday name)
FESTIVAL_KEYWORDS = ["diwali", "deepavali", "ugadi", "dussehra", "dasara", "eid",
                     "christmas", "holi", "pongal", "sankranti", "ganesh", "onam"]


def add_holiday_features(df: pd.DataFrame) -> pd.DataFrame:
    years = sorted(df["date"].dt.year.unique())
    # India national holidays plus Karnataka state holidays
    hol = holidays.India(subdiv="KA", years=range(years[0] - 1, years[-1] + 2))

    df["is_holiday"] = df["date"].dt.date.map(lambda d: int(d in hol))
    df["holiday_name"] = df["date"].dt.date.map(lambda d: hol.get(d, ""))
    df["is_festival"] = df["holiday_name"].str.lower().map(
        lambda n: int(any(k in n for k in FESTIVAL_KEYWORDS)))

    # Day before / after a holiday: demand often shifts around them
    hol_dates = pd.to_datetime(list(hol.keys()))
    df["day_before_holiday"] = (df["date"] + pd.Timedelta(days=1)).isin(hol_dates).astype(int)
    df["day_after_holiday"] = (df["date"] - pd.Timedelta(days=1)).isin(hol_dates).astype(int)

    # Calendar features
    df["weekday"] = df["date"].dt.dayofweek          # 0 = Monday
    df["is_weekend"] = (df["weekday"] >= 5).astype(int)
    df["month"] = df["date"].dt.month
    df["day_of_month"] = df["date"].dt.day
    return df


def fetch_bangalore_weather(start: str, end: str) -> pd.DataFrame:
    url = "https://archive-api.open-meteo.com/v1/archive"
    params = {
        "latitude": BANGALORE_LAT, "longitude": BANGALORE_LON,
        "start_date": start, "end_date": end,
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum",
        "timezone": "Asia/Kolkata",
    }
    r = requests.get(url, params=params, timeout=60)
    r.raise_for_status()
    d = r.json()["daily"]
    w = pd.DataFrame({
        "date": pd.to_datetime(d["time"]),
        "temp_max": d["temperature_2m_max"],
        "temp_min": d["temperature_2m_min"],
        "rain_mm": d["precipitation_sum"],
    })
    w["is_rainy"] = (w["rain_mm"].fillna(0) >= 2.5).astype(int)  # 2.5 mm = light rain or more
    return w


def main(src: str, dst: str):
    df = pd.read_csv(src, parse_dates=["date"])
    df = add_holiday_features(df)

    start = df["date"].min().strftime("%Y-%m-%d")
    end = df["date"].max().strftime("%Y-%m-%d")
    weather = fetch_bangalore_weather(start, end)
    weather.to_csv("bangalore_weather_cache.csv", index=False)  # keep a copy, avoids re-downloading
    df = df.merge(weather, on="date", how="left")

    df.to_csv(dst, index=False)
    print(f"Wrote {len(df)} rows to {dst}")
    print(df.filter(regex="date|holiday|festival|temp|rain").head())


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: python add_local_features.py input.csv output.csv")
    main(sys.argv[1], sys.argv[2])

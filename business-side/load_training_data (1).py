"""
Download public food-sales datasets from Kaggle and convert each into one common
daily table:  date | item | quantity | unit_price | source

Then combine them into training_daily.csv, ready for add_local_features.py.

Setup (run on your own computer):
    pip install pandas kagglehub
    # Kaggle login: create an API token at kaggle.com > Settings > API, then either
    #   put kaggle.json in ~/.kaggle/  or  set KAGGLE_USERNAME and KAGGLE_KEY.

Usage:
    python load_training_data.py                 # downloads and combines everything in SOURCES
    python load_training_data.py --local india_fast_food=ff.csv french_bakery=bakery.csv

IMPORTANT: I could not open these datasets from the build environment, so the column
names below are guesses matched by keyword. The script prints the real columns of every
file it reads. If a column is not detected, add its name to the CANDIDATES lists below.
"""
import argparse
import glob
import os
import sys
import pandas as pd

# ---- datasets -------------------------------------------------------------------------
# kind -> how to standardise.  Add more entries as you find more datasets.
SOURCES = [
    # Indian restaurant POS-style sales: fast food and beverages (cold coffee, panipuri, frankie...)
    {"name": "india_fast_food", "kaggle": "rajatsurana979/fast-food-sales-report", "kind": "transactions"},
    # French bakery daily sales: long history (2021-2022) for learning demand patterns
    {"name": "french_bakery", "kaggle": "matthieugimbert/french-bakery-daily-sales", "kind": "transactions"},
]

# Column-name guesses (lower-case, matched after stripping spaces/underscores)
CANDIDATES = {
    "date":       ["date", "transactiondate", "orderdate", "datetime", "timestamp", "dateoftransaction"],
    "item":       ["item", "itemname", "article", "product", "productname", "dish", "menuitem"],
    "quantity":   ["quantity", "qty", "units", "unitssold", "numberofitems", "orderquantity"],
    "unit_price": ["unitprice", "itemprice", "price", "priceperunit", "rate"],
}


def norm(s: str) -> str:
    return "".join(ch for ch in str(s).lower() if ch.isalnum())


def find_col(df: pd.DataFrame, key: str):
    lookup = {norm(c): c for c in df.columns}
    for cand in CANDIDATES[key]:
        if cand in lookup:
            return lookup[cand]
    return None


def read_any(folder_or_file: str) -> pd.DataFrame:
    """Read the biggest CSV (or Excel) in a folder, or the file itself."""
    if os.path.isfile(folder_or_file):
        files = [folder_or_file]
    else:
        files = glob.glob(os.path.join(folder_or_file, "**", "*.csv"), recursive=True) + \
                glob.glob(os.path.join(folder_or_file, "**", "*.xlsx"), recursive=True)
    if not files:
        raise FileNotFoundError(f"No CSV/XLSX found in {folder_or_file}")
    path = max(files, key=os.path.getsize)
    print(f"  reading {path}")
    df = pd.read_excel(path) if path.endswith(".xlsx") else pd.read_csv(path)
    print(f"  columns: {list(df.columns)}  rows: {len(df)}")
    return df


def parse_dates(col: pd.Series) -> pd.Series:
    """ISO dates (2021-01-02) and month-first dates (8/23/2022, 07-03-2022) both work.
    Ambiguous dates such as 07-03-2022 are read as month-first (checked against Balaji data)."""
    return pd.to_datetime(col.astype(str).str.strip(), format="mixed", dayfirst=False,
                          errors="coerce").dt.normalize()


def standardise_transactions(df: pd.DataFrame, source: str) -> pd.DataFrame:
    """Transaction-level rows -> daily quantity per item."""
    cols = {k: find_col(df, k) for k in CANDIDATES}
    missing = [k for k in ("date", "item") if cols[k] is None]
    if missing:
        raise ValueError(f"[{source}] could not find column(s) {missing}. "
                         f"Columns present: {list(df.columns)}. Add the right names to CANDIDATES.")

    out = pd.DataFrame()
    out["date"] = parse_dates(df[cols["date"]])
    out["item"] = df[cols["item"]].astype(str).str.strip().str.title()
    # If there is no quantity column, each row is one unit sold
    out["quantity"] = pd.to_numeric(df[cols["quantity"]], errors="coerce") if cols["quantity"] else 1
    out["unit_price"] = (pd.to_numeric(df[cols["unit_price"]].astype(str)
                                       .str.replace(",", ".", regex=False)      # "0,90 EUR" -> "0.90"
                                       .str.replace(r"[^0-9.\-]", "", regex=True), errors="coerce")
                         if cols["unit_price"] else float("nan"))

    before = len(out)
    out = out.dropna(subset=["date", "item", "quantity"])
    out = out[(out["quantity"] > 0) & (out["item"] != "") & (out["item"].str.lower() != "nan")]
    print(f"  dropped {before - len(out)} unusable rows")

    daily = (out.groupby(["date", "item"], as_index=False)
                .agg(quantity=("quantity", "sum"), unit_price=("unit_price", "mean")))
    daily["source"] = source
    return daily


def fill_missing_days(daily: pd.DataFrame) -> pd.DataFrame:
    """Add quantity=0 on days an item had no sales, between its first and last sale date.
    Needed so the model sees real zero-demand days. Only filled within each source's date range."""
    parts = []
    for (source, item), g in daily.groupby(["source", "item"]):
        full = pd.date_range(g["date"].min(), g["date"].max(), freq="D")
        g = g.set_index("date").reindex(full)
        g["item"], g["source"] = item, source
        g["quantity"] = g["quantity"].fillna(0)
        g["unit_price"] = g["unit_price"].ffill().bfill()
        parts.append(g.rename_axis("date").reset_index())
    return pd.concat(parts, ignore_index=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--local", nargs="+", metavar="NAME=PATH",
                    help="CSV files you downloaded yourself, e.g. india_fast_food=ff.csv french_bakery=bakery.csv")
    ap.add_argument("--kind", default="transactions")
    ap.add_argument("--name", default="local_file")
    ap.add_argument("--out", default="training_daily.csv")
    ap.add_argument("--min-days", type=int, default=60,
                    help="drop items with fewer than this many days of history")
    args = ap.parse_args()

    frames = []
    if args.local:
        todo = []
        for item in args.local:
            name, _, path = item.partition("=")
            if not path:
                name, path = args.name, item
            todo.append({"name": name, "path": path, "kind": args.kind})
    else:
        import kagglehub  # imported here so --local works without it
        todo = []
        for s in SOURCES:
            print(f"Downloading {s['kaggle']} ...")
            try:
                path = kagglehub.dataset_download(s["kaggle"])
            except Exception as e:
                print(f"  FAILED: {e}\n  (check the slug on kaggle.com, or download manually and use --local)")
                continue
            todo.append({"name": s["name"], "path": path, "kind": s["kind"]})

    for s in todo:
        print(f"Processing {s['name']}")
        try:
            df = read_any(s["path"])
            frames.append(standardise_transactions(df, s["name"]))
        except Exception as e:
            print(f"  SKIPPED: {e}")

    if not frames:
        sys.exit("No dataset could be loaded.")

    daily = fill_missing_days(pd.concat(frames, ignore_index=True))
    days = daily.groupby(["source", "item"])["date"].transform("nunique")
    daily = daily[days >= args.min_days].sort_values(["source", "item", "date"])

    daily.to_csv(args.out, index=False)
    print(f"\nWrote {len(daily)} rows to {args.out}")
    print(daily.groupby("source").agg(items=("item", "nunique"), first=("date", "min"), last=("date", "max"),
                                      days=("date", "nunique")))
    print("\nNext: python add_local_features.py", args.out, "training_features.csv")


if __name__ == "__main__":
    main()

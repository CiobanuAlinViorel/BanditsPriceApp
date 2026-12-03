"""Turn the UCI Online Retail II transactions into the product catalog used by the simulator.

Pipeline: download -> clean -> weekly list price and orders per product ->
price elasticity per product (log-log regression + shrinkage) -> data/processed/products.json

Dataset: Chen, D. (2012). Online Retail II. UCI Machine Learning Repository.
https://doi.org/10.24432/C5CG6D (CC BY 4.0)
"""

import argparse
import io
import urllib.request
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

from .catalog import CATALOG_PATH, PROJECT_ROOT, Product, candidate_prices, save_catalog

DATA_URL = "https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip"
RAW_DIR = PROJECT_ROOT / "data" / "raw"
XLSX_NAME = "online_retail_II.xlsx"
CSV_NAME = "online_retail_II.csv.gz"
COLUMNS = {"Invoice": "invoice", "StockCode": "stock_code", "Description": "description", "Quantity": "quantity",
           "InvoiceDate": "invoice_date", "Price": "price", "Customer ID": "customer_id", "Country": "country"}


def download(raw_dir=RAW_DIR) -> Path:
    raw_dir = Path(raw_dir)
    target = raw_dir / XLSX_NAME
    if not target.exists():
        raw_dir.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(DATA_URL, timeout=300) as response:
            zipfile.ZipFile(io.BytesIO(response.read())).extract(XLSX_NAME, raw_dir)
    return target


def load_transactions(raw_dir=RAW_DIR) -> pd.DataFrame:
    """All ~1M order lines. The first call reads the Excel file (slow, ~2 min) and caches it as CSV."""
    cache = Path(raw_dir) / CSV_NAME
    if not cache.exists():
        sheets = pd.read_excel(download(raw_dir), sheet_name=None, dtype={"Invoice": str, "StockCode": str})
        pd.concat(sheets.values(), ignore_index=True).to_csv(cache, index=False)
    df = pd.read_csv(cache, dtype={"Invoice": str, "StockCode": str}, parse_dates=["InvoiceDate"])
    return df.rename(columns=COLUMNS)


def clean_transactions(df: pd.DataFrame) -> pd.DataFrame:
    """Keep real product sales to registered customers."""
    df = df.drop_duplicates()
    keep = (
        ~df.invoice.str.startswith("C")  # cancellations
        & (df.quantity > 0)
        & (df.price > 0)
        & df.stock_code.str.match(r"^\d{5}[A-Za-z]?$")  # drops POST, DOT, BANK CHARGES, AMAZONFEE...
        & df.customer_id.notna()  # guest orders use a different (marked-up) price list
    )
    df = df[keep].copy()
    df["week"] = df.invoice_date.dt.to_period("W").dt.start_time
    return df


def weekly_sales(df: pd.DataFrame, max_quantity: int = 12) -> pd.DataFrame:
    """One row per product and week: the list price (most common price on small orders, so
    bulk discounts don't count as price changes), the number of orders, and the product's
    share of all shop orders that week (removes seasonality and overall traffic changes)."""
    shop_orders = df.groupby("week").invoice.nunique().rename("shop_orders")
    small = df[df.quantity <= max_quantity]
    counts = small.groupby(["stock_code", "week", "price"]).size().rename("lines").reset_index()
    list_price = (counts.sort_values(["lines", "price"], ascending=[False, True])
                  .drop_duplicates(["stock_code", "week"])[["stock_code", "week", "price"]])
    orders = small.groupby(["stock_code", "week"]).invoice.nunique().rename("orders").reset_index()
    weekly = list_price.merge(orders, on=["stock_code", "week"]).join(shop_orders, on="week")
    weekly["share"] = weekly.orders / weekly.shop_orders
    return weekly.sort_values(["stock_code", "week"]).reset_index(drop=True)


def estimate_elasticity(weekly_product: pd.DataFrame, min_weeks_per_price: int = 4,
                        prior_mean: float = -1.0, prior_sd: float = 0.75) -> dict | None:
    """Regress log(share of orders) on log(list price). The slope is the price elasticity.

    Price changes in this shop are small and rare, so raw slopes are noisy. We shrink them
    towards ``prior_mean`` (a typical retail elasticity): the less precise the estimate,
    the more it is pulled towards the prior.
    """
    counts = weekly_product.price.value_counts()
    levels = sorted(counts[counts >= min_weeks_per_price].index)
    if len(levels) < 2:
        return None
    rows = weekly_product[weekly_product.price.isin(levels)]
    x, y = np.log(rows.price.to_numpy()), np.log(rows.share.to_numpy())
    slope, intercept = np.polyfit(x, y, 1)
    residuals = y - (intercept + slope * x)
    se = float(np.sqrt(residuals @ residuals / (len(x) - 2) / ((x - x.mean()) ** 2).sum()))
    w_data, w_prior = 1 / se**2, 1 / prior_sd**2
    return {
        "weeks": len(rows),
        "price_levels": [float(p) for p in levels],
        "log_price_range": float(np.log(levels[-1] / levels[0])),
        "elasticity_raw": float(slope),
        "elasticity_se": se,
        "elasticity_shrunk": float((slope * w_data + prior_mean * w_prior) / (w_data + w_prior)),
    }


def build_catalog(df: pd.DataFrame, n_products: int = 8, base_conversion: float = 0.10, top_n: int = 300,
                  min_weeks: int = 52, max_se: float = 1.0, min_log_price_range: float = 0.1,
                  elasticity_bounds: tuple[float, float] = (-3.0, -0.4)) -> tuple[list[Product], pd.DataFrame]:
    """Pick popular products whose list price changed enough over time to say something about
    price sensitivity, at most one per product family, and calibrate their demand curves.

    Returns the products and a table with the evidence for every candidate considered."""
    orders = df.groupby("stock_code").invoice.nunique().sort_values(ascending=False).head(top_n)
    top = df[df.stock_code.isin(orders.index)]
    names = top.groupby("stock_code").description.agg(lambda s: " ".join(s.mode().iat[0].split()))
    weekly = weekly_sales(top)

    rows = []
    for code, g in weekly.groupby("stock_code"):
        est = estimate_elasticity(g)
        if est is None:
            continue
        current = float(g.price.tail(8).mode().iat[0])
        rows.append({"stock_code": code, "name": names[code], "orders": int(orders[code]),
                     "current_price": current, **est})
    evidence = pd.DataFrame(rows).sort_values("orders", ascending=False).reset_index(drop=True)
    evidence["eligible"] = ((evidence.weeks >= min_weeks) & (evidence.elasticity_se <= max_se)
                            & (evidence.log_price_range >= min_log_price_range))
    evidence["elasticity"] = evidence.elasticity_shrunk.clip(*elasticity_bounds)

    products, used_words, used_patterns = [], set(), set()
    for row in evidence[evidence.eligible].itertuples():
        words = row.name.split()
        family = {words[0], words[-1]}
        pattern = tuple(row.price_levels)
        if family & used_words or pattern in used_patterns:
            continue
        used_words |= family
        used_patterns.add(pattern)
        products.append(Product(
            id=row.stock_code,
            name=row.name.title(),
            current_price=float(row.current_price),
            prices=candidate_prices(row.current_price),
            elasticity=round(float(row.elasticity), 3),
            base_conversion=base_conversion,
            data={"orders": int(row.orders), "weeks": int(row.weeks), "price_levels": list(row.price_levels),
                  **{k: round(float(getattr(row, k)), 3)
                     for k in ("elasticity_raw", "elasticity_se", "elasticity_shrunk")}},
        ))
        if len(products) == n_products:
            break
    evidence["selected"] = evidence.stock_code.isin([p.id for p in products])
    return products, evidence


def main() -> None:
    parser = argparse.ArgumentParser(description="Build data/processed/products.json from UCI Online Retail II")
    parser.add_argument("--products", type=int, default=8)
    parser.add_argument("--base-conversion", type=float, default=0.10,
                        help="assumed share of visitors who buy at the current price")
    args = parser.parse_args()

    df = clean_transactions(load_transactions())
    products, _ = build_catalog(df, n_products=args.products, base_conversion=args.base_conversion)
    meta = {"source": "UCI Online Retail II (Chen, 2012), https://doi.org/10.24432/C5CG6D, CC BY 4.0",
            "base_conversion": args.base_conversion}
    path = save_catalog(products, CATALOG_PATH, meta)
    for p in products:
        best = p.prices[p.best_arm]
        print(f"{p.id:7s} {p.name[:38]:38s} now £{p.current_price:<5} elasticity {p.elasticity:+.2f}"
              f"  arms {p.prices}  best £{best}")
    print(f"saved {len(products)} products to {path}")


if __name__ == "__main__":
    main()

import numpy as np
import pandas as pd
import pytest

from bandit_pricing.catalog import CATALOG_PATH, Product, candidate_prices, load_catalog, save_catalog
from bandit_pricing.data import clean_transactions, estimate_elasticity, weekly_sales


def make_lines(rows):
    df = pd.DataFrame(rows, columns=["invoice", "stock_code", "description", "quantity", "invoice_date", "price",
                                     "customer_id", "country"])
    df["invoice_date"] = pd.to_datetime(df.invoice_date)
    return df


def test_clean_transactions_keeps_only_real_sales():
    df = make_lines([
        ["1", "22423", "CAKESTAND", 2, "2010-01-04", 12.75, 1.0, "UK"],
        ["1", "22423", "CAKESTAND", 2, "2010-01-04", 12.75, 1.0, "UK"],  # duplicate
        ["C2", "22423", "CAKESTAND", -1, "2010-01-05", 12.75, 1.0, "UK"],  # cancellation
        ["3", "POST", "POSTAGE", 1, "2010-01-05", 18.0, 1.0, "UK"],  # not a product
        ["4", "85123A", "T-LIGHT HOLDER", 6, "2010-01-06", 2.95, None, "UK"],  # guest order
        ["5", "85123A", "T-LIGHT HOLDER", 6, "2010-01-06", 0.0, 2.0, "UK"],  # free
        ["6", "85123A", "T-LIGHT HOLDER", 6, "2010-01-06", 2.95, 2.0, "UK"],
    ])
    clean = clean_transactions(df)
    assert clean.invoice.tolist() == ["1", "6"]
    assert clean.week.notna().all()


def test_weekly_sales_ignores_bulk_discounts():
    df = clean_transactions(make_lines([
        ["1", "11111", "MUG", 2, "2010-01-04", 1.25, 1.0, "UK"],
        ["2", "11111", "MUG", 4, "2010-01-05", 1.25, 2.0, "UK"],
        ["3", "11111", "MUG", 100, "2010-01-05", 0.85, 3.0, "UK"],  # bulk price
        ["4", "22222", "BAG", 1, "2010-01-05", 3.00, 3.0, "UK"],
    ]))
    weekly = weekly_sales(df).set_index("stock_code")
    assert weekly.loc["11111", "price"] == 1.25
    assert weekly.loc["11111", "orders"] == 2
    assert weekly.loc["11111", "shop_orders"] == 4
    assert weekly.loc["11111", "share"] == pytest.approx(0.5)


def test_estimate_elasticity_recovers_true_slope():
    rng = np.random.default_rng(0)
    prices = np.repeat([1.95, 2.25, 2.55], 20)
    share = 0.02 * (prices / 2.25) ** -2.0 * np.exp(rng.normal(0, 0.01, prices.size))
    est = estimate_elasticity(pd.DataFrame({"price": prices, "share": share}))
    assert est["elasticity_raw"] == pytest.approx(-2.0, abs=0.05)
    assert est["elasticity_shrunk"] == pytest.approx(-2.0, abs=0.05)
    assert est["price_levels"] == [1.95, 2.25, 2.55]


def test_noisy_estimates_are_shrunk_towards_prior():
    rng = np.random.default_rng(1)
    prices = np.repeat([2.00, 2.08], 10)
    share = 0.02 * np.exp(rng.normal(0, 0.5, prices.size))
    est = estimate_elasticity(pd.DataFrame({"price": prices, "share": share}), prior_mean=-1.0)
    assert abs(est["elasticity_shrunk"] + 1.0) < abs(est["elasticity_raw"] + 1.0)


def test_single_price_gives_no_estimate():
    assert estimate_elasticity(pd.DataFrame({"price": [2.0] * 10, "share": [0.01] * 10})) is None


def test_catalog_round_trip(tmp_path):
    product = Product(id="X1", name="Mug", current_price=2.0, prices=candidate_prices(2.0), elasticity=-1.5,
                      base_conversion=0.1, data={"weeks": 60})
    path = save_catalog([product], tmp_path / "products.json")
    assert load_catalog(path) == {"X1": product}
    assert product.prices == (1.4, 1.7, 2.0, 2.3, 2.6)
    assert product.true_conversions[2] == pytest.approx(0.1)
    assert product.best_arm == int(np.argmax(product.true_revenues))


def test_committed_catalog_is_valid():
    products = load_catalog(CATALOG_PATH)
    assert len(products) >= 4
    for p in products.values():
        assert len(p.prices) == 5 and p.current_price in p.prices
        assert -3.0 <= p.elasticity <= -0.4
        assert np.all(np.diff(p.true_conversions) < 0)

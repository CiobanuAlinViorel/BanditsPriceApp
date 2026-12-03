"""FastAPI backend.

Shop:  a Thompson Sampling bandit picks the price for every visitor and learns from buy / leave.
Admin: inspect the bandit's beliefs, grade its prediction against the simulator's hidden truth,
       simulate traffic, and compare bandits with a classic A/B test.

Run from the project root:  uvicorn api.main:app --reload
"""

import base64
import os
import secrets
from pathlib import Path

import numpy as np
from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from scipy import stats

from bandit_pricing.catalog import CATALOG_PATH, PROJECT_ROOT, Product, load_catalog
from bandit_pricing.experiment import default_policies, run_experiment
from bandit_pricing.policies import ThompsonSampling

from .store import Store

DB_PATH = Path(os.environ.get("BANDIT_DB", PROJECT_ROOT / "data" / "shop.db"))
FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"
APP_USERNAME = os.environ.get("APP_USERNAME", "admin")
APP_PASSWORD = os.environ.get("APP_PASSWORD")
MIN_VISITORS_FOR_VERDICT = 100
CLOSE_ENOUGH = 0.95
HISTORY_POINTS = 120
BELIEF_POINTS = 150


class Outcome(BaseModel):
    bought: bool


class SimulateRequest(BaseModel):
    visitors: int = Field(1000, ge=1, le=20_000)
    seed: int | None = None


class CompareRequest(BaseModel):
    visitors: int = Field(20_000, ge=500, le=50_000)
    runs: int = Field(50, ge=5, le=200)
    ab_test_visitors: int | None = Field(None, ge=0, description="defaults to 25% of visitors")
    epsilon: float = Field(0.1, ge=0, le=1)
    seed: int = 0


def product_info(product: Product, truth: bool = False) -> dict:
    info = {"id": product.id, "name": product.name, "current_price": product.current_price,
            "prices": list(product.prices)}
    if truth:
        info |= {"elasticity": product.elasticity, "base_conversion": product.base_conversion,
                 "data": product.data, "true_conversions": product.true_conversions.tolist(),
                 "true_revenues": product.true_revenues.tolist(), "best_arm": product.best_arm,
                 "best_price": product.prices[product.best_arm]}
    return info


def judge(product: Product, recommended: int, confidence: float, visitors: int) -> dict:
    """Grade the bandit's predicted best price against the simulator's true best price."""
    rev, best = product.true_revenues, product.best_arm
    efficiency = float(rev[recommended] / rev[best])
    predicted, true_best = product.prices[recommended], product.prices[best]
    if visitors < MIN_VISITORS_FOR_VERDICT:
        status = "learning"
        message = f"Only {visitors} visitors so far: simulate more traffic before judging the prediction."
    elif recommended == best:
        status = "correct"
        message = f"The bandit predicts £{predicted:.2f}, which is the true best price."
    elif efficiency >= CLOSE_ENOUGH:
        status = "close"
        message = (f"The bandit predicts £{predicted:.2f}; the true best is £{true_best:.2f}, but the predicted price "
                   f"still earns {efficiency:.1%} of the best possible revenue.")
    else:
        status = "wrong"
        message = (f"The bandit predicts £{predicted:.2f}, but the true best is £{true_best:.2f}: the predicted price "
                   f"earns only {efficiency:.1%} of the best possible revenue.")
    if status != "learning":
        message += f" It is {confidence:.0%} sure about its prediction."
    return {"status": status, "efficiency": efficiency, "confidence": confidence, "message": message}


def history_series(product: Product, arms: np.ndarray) -> dict:
    """Cumulative revenue lost by the live bandit vs. an even A/B split, and the share of
    visitors per price over a trailing window."""
    rev = product.true_revenues
    if len(arms) == 0:
        return {"visitors": [], "revenue_lost": [], "revenue_lost_ab_test": [], "allocation": []}
    lost = np.cumsum(rev[product.best_arm] - rev[arms])
    points = np.unique(np.linspace(1, len(arms), min(HISTORY_POINTS, len(arms))).round().astype(int))
    shown = np.vstack([np.zeros(len(rev)), np.cumsum(np.eye(len(rev))[arms], axis=0)])
    starts = np.maximum(points - max(50, len(arms) // 20), 0)
    allocation = (shown[points] - shown[starts]) / (points - starts)[:, None]
    return {"visitors": points.tolist(), "revenue_lost": lost[points - 1].tolist(),
            "revenue_lost_ab_test": (points * (rev[product.best_arm] - rev.mean())).tolist(),
            "allocation": allocation.tolist()}


def belief_curves(bandit: ThompsonSampling) -> dict:
    """Density of the bandit's belief about revenue per visitor (price x conversion) for each price."""
    alpha, beta = (x[0] for x in bandit.posterior())
    upper = float((bandit.prices * stats.beta.ppf(0.999, alpha, beta)).max())
    x = np.linspace(0, upper, BELIEF_POINTS)
    curves = [stats.beta.pdf(x / p, a, b) / p for p, a, b in zip(bandit.prices, alpha, beta)]
    return {"x": x.tolist(), "densities": np.nan_to_num(curves).tolist()}


def add_password(app: FastAPI, username: str, password: str) -> None:
    """Protect every page and API call with HTTP Basic auth (the browser shows a login dialog)."""
    expected = ("Basic " + base64.b64encode(f"{username}:{password}".encode()).decode()).encode()

    @app.middleware("http")
    async def require_password(request: Request, call_next):
        if not secrets.compare_digest(request.headers.get("authorization", "").encode(), expected):
            return Response(status_code=401, headers={"WWW-Authenticate": 'Basic realm="Bandit shop"'})
        return await call_next(request)


def create_app(db_path=DB_PATH, catalog_path=CATALOG_PATH, password=APP_PASSWORD, username=APP_USERNAME) -> FastAPI:
    app = FastAPI(title="Bandit pricing shop")
    if password:
        add_password(app, username, password)
    store = Store(db_path)
    catalog = load_catalog(catalog_path)

    def get_product(product_id: str) -> Product:
        if product_id not in catalog:
            raise HTTPException(404, f"Unknown product {product_id}")
        return catalog[product_id]

    def live_bandit(product: Product, seed: int | None = 0) -> ThompsonSampling:
        """Rebuild the bandit from the stored counts. Read-only views use a fixed seed so the
        Monte Carlo 'P(best)' numbers are identical across panels; picking prices uses fresh randomness."""
        bandit = ThompsonSampling(product.prices, seed=seed)
        bandit.shows[0], bandit.sales[0] = store.counts(product.id, len(product.prices))
        return bandit

    def product_state(product: Product) -> dict:
        bandit = live_bandit(product)
        arms, bought = store.history(product.id)
        prices, rev = np.asarray(product.prices), product.true_revenues
        recommended = int(bandit.recommend()[0])
        prob_best = bandit.prob_best()[0]
        conv = bandit.conversion_estimates()[0]
        low, high = (x[0] for x in bandit.conversion_interval(0.9))
        return {
            "product": product_info(product, truth=True),
            "visitors": len(arms),
            "purchases": int(bought.sum()),
            "revenue": float((prices[arms] * bought).sum()),
            "revenue_lost": float((rev[product.best_arm] - rev[arms]).sum()),
            "revenue_lost_ab_test": float(len(arms) * (rev[product.best_arm] - rev.mean())),
            "arms": [{"price": float(prices[k]), "shows": int(bandit.shows[0, k]), "sales": int(bandit.sales[0, k]),
                      "conversion": float(conv[k]), "conversion_low": float(low[k]), "conversion_high": float(high[k]),
                      "revenue": float(prices[k] * conv[k]), "revenue_low": float(prices[k] * low[k]),
                      "revenue_high": float(prices[k] * high[k]), "prob_best": float(prob_best[k]),
                      "true_conversion": float(product.true_conversions[k]), "true_revenue": float(rev[k])}
                     for k in range(len(prices))],
            "recommended_arm": recommended,
            "recommended_price": float(prices[recommended]),
            "verdict": judge(product, recommended, float(prob_best[recommended]), len(arms)),
            "history": history_series(product, arms),
            "beliefs": belief_curves(bandit),
        }

    @app.get("/api/products")
    def list_products():
        return [product_info(p) for p in catalog.values()]

    @app.post("/api/products/{product_id}/visit")
    def visit(product_id: str):
        """A visitor opens the product page: the bandit decides which price they see."""
        product = get_product(product_id)
        arm = int(live_bandit(product, seed=None).select()[0])
        price = product.prices[arm]
        return {"visit_id": store.add_visit(product.id, arm, price), "product_id": product.id, "price": price}

    @app.post("/api/visits/{visit_id}/outcome")
    def record_outcome(visit_id: int, outcome: Outcome):
        visit = store.get_visit(visit_id)
        if visit is None:
            raise HTTPException(404, f"Unknown visit {visit_id}")
        if visit["bought"] is not None:
            raise HTTPException(409, "This visit already has an outcome")
        store.set_outcome(visit_id, outcome.bought)
        return {**visit, "bought": outcome.bought}

    @app.get("/api/admin/products")
    def overview():
        rows = []
        for product in catalog.values():
            bandit = live_bandit(product)
            recommended = int(bandit.recommend()[0])
            confidence = float(bandit.prob_best()[0, recommended])
            visitors = int(bandit.shows.sum())
            rows.append({**product_info(product, truth=True), "visitors": visitors,
                         "recommended_price": product.prices[recommended],
                         "verdict": judge(product, recommended, confidence, visitors)})
        return rows

    @app.get("/api/admin/products/{product_id}")
    def admin_state(product_id: str):
        return product_state(get_product(product_id))

    @app.post("/api/admin/products/{product_id}/simulate")
    def simulate(product_id: str, request: SimulateRequest):
        """Send simulated visitors (with the product's hidden demand curve) through the live bandit."""
        product = get_product(product_id)
        bandit = live_bandit(product, seed=request.seed)
        conversions = product.true_conversions
        rng = np.random.default_rng(None if request.seed is None else request.seed + 1)
        arms = np.empty(request.visitors, dtype=int)
        bought = np.empty(request.visitors, dtype=bool)
        for i in range(request.visitors):
            arm = bandit.select()
            outcome = rng.random(1) < conversions[arm]
            bandit.update(arm, outcome)
            arms[i], bought[i] = arm[0], outcome[0]
        prices = np.asarray(product.prices)[arms]
        store.add_visits(product.id, arms, prices, bought)
        return {"visitors": request.visitors, "purchases": int(bought.sum()),
                "revenue": float((prices * bought).sum()), "state": product_state(product)}

    @app.post("/api/admin/products/{product_id}/reset")
    def reset(product_id: str):
        product = get_product(product_id)
        store.reset(product.id)
        return product_state(product)

    @app.get("/api/admin/products/{product_id}/evaluate")
    def evaluate(product_id: str, price: float = Query(gt=0)):
        """The admin picks a price: how good is it, how good is the bandit's estimate of it,
        and did the bandit predict the best price?"""
        product = get_product(product_id)
        bandit = live_bandit(product)
        visitors = int(bandit.shows.sum())
        recommended = int(bandit.recommend()[0])
        prob_best = bandit.prob_best()[0]
        rev = product.true_revenues
        true_conversion = float(product.demand.conversion(price))
        true_revenue = price * true_conversion
        arm = next((k for k, p in enumerate(product.prices) if abs(p - price) < 0.005), None)
        estimate = None
        if arm is not None:
            low, high = (x[0, arm] for x in bandit.conversion_interval(0.9))
            est = float(bandit.conversion_estimates()[0, arm])
            estimate = {"shows": int(bandit.shows[0, arm]), "revenue": price * est, "revenue_low": price * low,
                        "revenue_high": price * high, "prob_best": float(prob_best[arm]),
                        "contains_truth": bool(low <= true_conversion <= high)}
        return {
            "price": price, "arm": arm, "true_conversion": true_conversion, "true_revenue": true_revenue,
            "estimate": estimate,
            "recommended_price": product.prices[recommended], "recommended_true_revenue": float(rev[recommended]),
            "best_price": product.prices[product.best_arm], "best_true_revenue": float(rev[product.best_arm]),
            "share_of_best": true_revenue / float(rev[product.best_arm]),
            "recommended_vs_chosen": float(rev[recommended]) / true_revenue - 1,
            "verdict": judge(product, recommended, float(prob_best[recommended]), visitors),
        }

    @app.post("/api/admin/products/{product_id}/compare")
    def compare(product_id: str, request: CompareRequest):
        """Offline experiment: many simulated shops per method, same visitors for every method."""
        product = get_product(product_id)
        ab_visitors = request.visitors // 4 if request.ab_test_visitors is None else request.ab_test_visitors
        result = run_experiment(product.prices, product.true_conversions,
                                default_policies(min(ab_visitors, request.visitors), request.epsilon),
                                n_visitors=request.visitors, n_runs=request.runs, seed=request.seed)
        return {**result.to_dict(), "ab_test_visitors": ab_visitors}

    if FRONTEND_DIST.exists():
        app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")
    return app


app = create_app()

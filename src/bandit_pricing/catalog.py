"""Products sold in the simulated shop: candidate prices plus the hidden demand curve."""

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from .demand import DemandModel

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CATALOG_PATH = PROJECT_ROOT / "data" / "processed" / "products.json"
PRICE_MULTIPLIERS = (0.7, 0.85, 1.0, 1.15, 1.3)


@dataclass(frozen=True)
class Product:
    id: str
    name: str
    current_price: float
    prices: tuple[float, ...]
    """Candidate prices (the bandit's arms)."""
    elasticity: float
    """Price elasticity at ``current_price``, estimated from the real transactions."""
    base_conversion: float
    """Assumed share of product-page visitors who buy at ``current_price``."""
    data: dict = field(default_factory=dict)
    """Evidence from the dataset (weeks observed, price levels, raw estimate...)."""

    @property
    def demand(self) -> DemandModel:
        return DemandModel.from_elasticity(self.current_price, self.base_conversion, self.elasticity)

    @property
    def true_conversions(self) -> np.ndarray:
        return self.demand.conversion(self.prices)

    @property
    def true_revenues(self) -> np.ndarray:
        return self.demand.expected_revenue(self.prices)

    @property
    def best_arm(self) -> int:
        return int(np.argmax(self.true_revenues))


def candidate_prices(current_price: float, multipliers=PRICE_MULTIPLIERS) -> tuple[float, ...]:
    return tuple(sorted({round(float(current_price) * m, 2) for m in multipliers}))


def load_catalog(path=CATALOG_PATH) -> dict[str, Product]:
    items = json.loads(Path(path).read_text(encoding="utf-8"))["products"]
    return {p["id"]: Product(**{**p, "prices": tuple(p["prices"])}) for p in items}


def save_catalog(products, path=CATALOG_PATH, meta: dict | None = None) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"meta": meta or {}, "products": [asdict(p) for p in products]}
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path

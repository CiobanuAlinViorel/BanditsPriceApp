"""Simulated customers: how likely one visitor is to buy at a given price."""

from dataclasses import dataclass

import numpy as np
from scipy.optimize import brentq


@dataclass(frozen=True)
class DemandModel:
    """Logit demand curve: P(buy | price) = 1 / (1 + exp(-(a - b * price))).

    Intuition: every visitor has a hidden maximum price they are willing to pay
    (drawn from a logistic distribution) and buys only if our price is below it.
    Higher prices -> fewer buyers, but more money per sale.
    """

    a: float
    b: float

    @classmethod
    def from_elasticity(cls, ref_price: float, ref_conversion: float, elasticity: float) -> "DemandModel":
        """Calibrate the curve so that at ``ref_price`` the conversion rate is
        ``ref_conversion`` and the price elasticity is ``elasticity``
        (e.g. -1.5 means +1% price -> -1.5% buyers)."""
        if elasticity >= 0:
            raise ValueError("elasticity must be negative")
        b = -elasticity / (ref_price * (1 - ref_conversion))
        a = np.log(ref_conversion / (1 - ref_conversion)) + b * ref_price
        return cls(float(a), float(b))

    def conversion(self, price):
        return 1.0 / (1.0 + np.exp(-(self.a - self.b * np.asarray(price, dtype=float))))

    def expected_revenue(self, price):
        """Average revenue per visitor = price * P(buy)."""
        return np.asarray(price, dtype=float) * self.conversion(price)

    def elasticity(self, price):
        price = np.asarray(price, dtype=float)
        return -self.b * price * (1 - self.conversion(price))

    def optimal_price(self) -> float:
        """Continuous revenue-maximising price: the point where elasticity = -1."""
        upper = (2 + max(self.a, 0.0)) / self.b
        return float(brentq(lambda p: self.elasticity(p) + 1, 1e-9, upper))

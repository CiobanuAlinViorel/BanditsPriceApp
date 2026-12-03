"""Run pricing policies against simulated visitors and measure the revenue lost while learning."""

from dataclasses import dataclass
from functools import partial

import numpy as np
from scipy import stats

from .policies import UCB1, ABTest, EpsilonGreedy, ThompsonSampling

CHUNK = 1000


@dataclass
class PolicyResult:
    name: str
    regret_mean: np.ndarray
    """Cumulative expected revenue lost vs. always charging the best price, at each checkpoint."""
    regret_low: np.ndarray
    regret_high: np.ndarray
    revenue_mean: np.ndarray
    """Cumulative revenue actually earned."""
    allocation: np.ndarray
    """(checkpoints, arms): share of visitors who saw each price since the previous checkpoint."""
    correct_rate: np.ndarray
    """Share of runs whose current prediction is the true best price."""
    final_recommendation: np.ndarray
    """(arms,): share of runs predicting each price at the end."""

    def to_dict(self) -> dict:
        return {k: (v.tolist() if isinstance(v, np.ndarray) else v) for k, v in vars(self).items()}


@dataclass
class ExperimentResult:
    prices: np.ndarray
    conversions: np.ndarray
    expected_revenue: np.ndarray
    best_arm: int
    visitors: np.ndarray
    policies: dict[str, PolicyResult]

    @property
    def optimal_revenue(self) -> np.ndarray:
        return self.visitors * self.expected_revenue[self.best_arm]

    def summary(self) -> list[dict]:
        best_total = self.optimal_revenue[-1]
        return [
            {
                "policy": name,
                "revenue_lost": r.regret_mean[-1],
                "revenue": r.revenue_mean[-1],
                "share_of_optimal_revenue": 1 - r.regret_mean[-1] / best_total,
                "found_best_price": r.correct_rate[-1],
            }
            for name, r in self.policies.items()
        ]

    def to_dict(self) -> dict:
        return {
            "prices": self.prices.tolist(),
            "conversions": self.conversions.tolist(),
            "expected_revenue": self.expected_revenue.tolist(),
            "best_arm": self.best_arm,
            "visitors": self.visitors.tolist(),
            "optimal_revenue": self.optimal_revenue.tolist(),
            "policies": {name: r.to_dict() for name, r in self.policies.items()},
            "summary": self.summary(),
        }


def default_policies(ab_test_visitors: int, epsilon: float = 0.1) -> dict:
    return {
        "A/B test": partial(ABTest, test_visitors=ab_test_visitors),
        "Epsilon-greedy": partial(EpsilonGreedy, epsilon=epsilon),
        "UCB1": UCB1,
        "Thompson Sampling": ThompsonSampling,
    }


def run_experiment(prices, conversions, policies: dict, n_visitors: int = 20_000, n_runs: int = 100,
                   seed: int = 0, n_points: int = 100) -> ExperimentResult:
    """Simulate ``n_runs`` shops with ``n_visitors`` each, for every policy.

    ``policies`` maps a display name to a factory ``make(prices, n_runs=..., seed=...)``
    (a Policy class or a ``functools.partial`` of one).
    """
    prices = np.asarray(prices, dtype=float)
    conversions = np.asarray(conversions, dtype=float)
    expected = prices * conversions
    best_arm = int(np.argmax(expected))
    checkpoints = np.unique(np.linspace(0, n_visitors, n_points + 1).round().astype(int)[1:])
    results = {
        name: _simulate(name, make(prices, n_runs=n_runs, seed=seed + 1 + i), conversions, best_arm,
                        n_visitors, checkpoints, seed)
        for i, (name, make) in enumerate(policies.items())
    }
    return ExperimentResult(prices, conversions, expected, best_arm, checkpoints, results)


def _simulate(name, policy, conversions, best_arm, n_visitors, checkpoints, seed) -> PolicyResult:
    expected = policy.prices * conversions
    regret = np.zeros(policy.n_runs)
    revenue = np.zeros(policy.n_runs)
    window = np.zeros(policy.n_arms)
    rec = {k: [] for k in ("regret_mean", "regret_low", "regret_high", "revenue_mean", "allocation", "correct_rate")}
    cp = 0
    for start in range(0, n_visitors, CHUNK):
        # Same visitors for every policy: u is each visitor's hidden willingness to pay,
        # and they buy when u < conversion(price) (cheaper price -> more likely to buy).
        u = np.random.default_rng([seed, start]).random((min(CHUNK, n_visitors - start), policy.n_runs))
        for offset, u_t in enumerate(u):
            arms = policy.select()
            bought = u_t < conversions[arms]
            policy.update(arms, bought)
            regret += expected[best_arm] - expected[arms]
            revenue += policy.prices[arms] * bought
            window += np.bincount(arms, minlength=policy.n_arms)
            if start + offset + 1 == checkpoints[cp]:
                low, high = np.percentile(regret, [10, 90])
                rec["regret_mean"].append(regret.mean())
                rec["regret_low"].append(low)
                rec["regret_high"].append(high)
                rec["revenue_mean"].append(revenue.mean())
                rec["allocation"].append(window / window.sum())
                rec["correct_rate"].append((policy.recommend() == best_arm).mean())
                window[:] = 0
                cp += 1
    final = np.bincount(policy.recommend(), minlength=policy.n_arms) / policy.n_runs
    return PolicyResult(name, **{k: np.array(v) for k, v in rec.items()}, final_recommendation=final)


def ab_test_sample_size(conversion: float, relative_effect: float, alpha: float = 0.05, power: float = 0.8) -> int:
    """Visitors needed per price for a classic two-sided A/B test to detect a relative
    change ``relative_effect`` (e.g. 0.05 = 5%) in revenue per visitor."""
    z = stats.norm.ppf(1 - alpha / 2) + stats.norm.ppf(power)
    return int(np.ceil(2 * z**2 * (1 - conversion) / (relative_effect**2 * conversion)))

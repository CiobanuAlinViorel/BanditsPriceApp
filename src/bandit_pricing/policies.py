"""Pricing policies: each one decides which candidate price (arm) the next visitor sees.

Every policy is vectorised over ``n_runs`` independent shops, so hundreds of
simulations run in parallel with numpy. The live API simply uses ``n_runs=1``.
State is just two counters per arm: how often a price was shown and how many
sales it produced.
"""

import numpy as np
from scipy import stats


def argmax_random(values: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Row-wise argmax that breaks ties at random instead of always taking the first arm."""
    is_max = values == values.max(axis=1, keepdims=True)
    return (rng.random(values.shape) * is_max).argmax(axis=1)


class Policy:
    name = "Policy"

    def __init__(self, prices, n_runs: int = 1, seed=None):
        self.prices = np.asarray(prices, dtype=float)
        self.n_arms = len(self.prices)
        self.n_runs = n_runs
        self.rng = np.random.default_rng(seed)
        self.shows = np.zeros((n_runs, self.n_arms))
        self.sales = np.zeros((n_runs, self.n_arms))

    def select(self) -> np.ndarray:
        """Return the arm index to show to the next visitor, one per run."""
        raise NotImplementedError

    def update(self, arms: np.ndarray, bought: np.ndarray) -> None:
        rows = np.arange(self.n_runs)
        self.shows[rows, arms] += 1
        self.sales[rows, arms] += bought

    def conversion_estimates(self) -> np.ndarray:
        return np.divide(self.sales, self.shows, out=np.zeros_like(self.sales), where=self.shows > 0)

    def revenue_estimates(self) -> np.ndarray:
        """Estimated revenue per visitor for each price."""
        return self.prices * self.conversion_estimates()

    def recommend(self) -> np.ndarray:
        """The policy's prediction of the best price (arm index), one per run."""
        return np.argmax(self.revenue_estimates(), axis=1)


class ABTest(Policy):
    """Classic A/B/n test: split traffic evenly at random during the test, then keep the winner forever."""

    name = "A/B test"

    def __init__(self, prices, n_runs: int = 1, seed=None, test_visitors: int = 2000):
        super().__init__(prices, n_runs, seed)
        self.test_visitors = test_visitors
        self.winner = np.full(n_runs, -1)

    def select(self) -> np.ndarray:
        testing = self.shows.sum(axis=1) < self.test_visitors
        finished = ~testing & (self.winner < 0)
        if finished.any():
            self.winner[finished] = super().recommend()[finished]
        return np.where(testing, self.rng.integers(self.n_arms, size=self.n_runs), self.winner)

    def recommend(self) -> np.ndarray:
        return np.where(self.winner >= 0, self.winner, super().recommend())


class EpsilonGreedy(Policy):
    """Show the best-looking price, except for a fraction ``epsilon`` of visitors who get a random price."""

    name = "Epsilon-greedy"

    def __init__(self, prices, n_runs: int = 1, seed=None, epsilon: float = 0.1):
        super().__init__(prices, n_runs, seed)
        self.epsilon = epsilon

    def select(self) -> np.ndarray:
        estimates = np.where(self.shows > 0, self.revenue_estimates(), np.inf)
        greedy = argmax_random(estimates, self.rng)
        explore = self.rng.random(self.n_runs) < self.epsilon
        return np.where(explore, self.rng.integers(self.n_arms, size=self.n_runs), greedy)


class UCB1(Policy):
    """Optimism under uncertainty: pick the price with the highest upper confidence bound.

    Rewards are revenue / max price so they lie in [0, 1], as UCB1 requires.
    """

    name = "UCB1"

    def select(self) -> np.ndarray:
        t = self.shows.sum(axis=1, keepdims=True)
        mean = self.revenue_estimates() / self.prices.max()
        bonus = np.sqrt(2 * np.log(np.maximum(t, 1)) / np.maximum(self.shows, 1))
        return argmax_random(np.where(self.shows > 0, mean + bonus, np.inf), self.rng)


class ThompsonSampling(Policy):
    """Keep a Beta belief about the conversion rate of each price; for every visitor,
    draw one plausible conversion rate per price and show the price whose draw earns the most."""

    name = "Thompson Sampling"

    def __init__(self, prices, n_runs: int = 1, seed=None, prior: tuple[float, float] = (1.0, 1.0)):
        super().__init__(prices, n_runs, seed)
        self.prior = prior

    def posterior(self) -> tuple[np.ndarray, np.ndarray]:
        return self.prior[0] + self.sales, self.prior[1] + self.shows - self.sales

    def select(self) -> np.ndarray:
        alpha, beta = self.posterior()
        return np.argmax(self.prices * self.rng.beta(alpha, beta), axis=1)

    def conversion_estimates(self) -> np.ndarray:
        alpha, beta = self.posterior()
        return alpha / (alpha + beta)

    def conversion_interval(self, level: float = 0.9) -> tuple[np.ndarray, np.ndarray]:
        alpha, beta = self.posterior()
        tail = (1 - level) / 2
        return stats.beta.ppf(tail, alpha, beta), stats.beta.ppf(1 - tail, alpha, beta)

    def prob_best(self, n_samples: int = 4000) -> np.ndarray:
        """Probability (under the current beliefs) that each price is the revenue-maximising one."""
        alpha, beta = self.posterior()
        draws = self.rng.beta(alpha, beta, size=(n_samples, *alpha.shape)) * self.prices
        best = draws.argmax(axis=-1)
        return np.stack([(best == k).mean(axis=0) for k in range(self.n_arms)], axis=-1)


POLICIES = {
    "ab_test": ABTest,
    "epsilon_greedy": EpsilonGreedy,
    "ucb1": UCB1,
    "thompson": ThompsonSampling,
}

import numpy as np
import pytest

from bandit_pricing.policies import UCB1, ABTest, EpsilonGreedy, ThompsonSampling, argmax_random

PRICES = np.array([1.0, 2.0, 3.0])
CONVERSIONS = np.array([0.5, 0.4, 0.1])  # revenue per visitor 0.5, 0.8, 0.3 -> best arm is 1


def play(policy, n_visitors, seed=0):
    rng = np.random.default_rng(seed)
    for _ in range(n_visitors):
        arms = policy.select()
        policy.update(arms, rng.random(policy.n_runs) < CONVERSIONS[arms])
    return policy


@pytest.mark.parametrize("cls", [ABTest, EpsilonGreedy, UCB1, ThompsonSampling])
def test_select_returns_one_valid_arm_per_run(cls):
    policy = cls(PRICES, n_runs=7, seed=1)
    arms = policy.select()
    assert arms.shape == (7,)
    assert set(arms) <= {0, 1, 2}


def test_update_counts_shows_and_sales():
    policy = ThompsonSampling(PRICES, n_runs=2)
    policy.update(np.array([0, 2]), np.array([True, False]))
    assert policy.shows.tolist() == [[1, 0, 0], [0, 0, 1]]
    assert policy.sales.tolist() == [[1, 0, 0], [0, 0, 0]]


def test_argmax_random_breaks_ties_randomly():
    rng = np.random.default_rng(0)
    values = np.tile([1.0, 3.0, 3.0], (2000, 1))
    picks = argmax_random(values, rng)
    assert set(picks) == {1, 2}
    assert 0.4 < (picks == 1).mean() < 0.6


@pytest.mark.parametrize("cls", [EpsilonGreedy, UCB1, ThompsonSampling])
def test_bandits_concentrate_on_best_price(cls):
    policy = play(cls(PRICES, n_runs=20, seed=3), 3000)
    share_best = policy.shows[:, 1].sum() / policy.shows.sum()
    assert share_best > 0.6
    assert (policy.recommend() == 1).mean() >= 0.9


def test_ab_test_splits_evenly_then_commits_to_winner():
    policy = play(ABTest(PRICES, n_runs=50, seed=4, test_visitors=1500), 1500)
    assert np.all(policy.shows.min(axis=1) > 400)
    assert np.all(policy.winner == -1)
    before = policy.shows.copy()
    play(policy, 500, seed=5)
    assert np.all(policy.winner >= 0)
    added = policy.shows - before
    assert np.all(added[np.arange(50), policy.winner] == 500)
    assert np.all(policy.recommend() == policy.winner)


def test_thompson_beliefs():
    policy = play(ThompsonSampling(PRICES, seed=6), 2000)
    prob = policy.prob_best()
    assert prob.sum() == pytest.approx(1.0)
    assert prob[0, 1] > 0.9
    low, high = policy.conversion_interval(0.9)
    assert np.all(low < policy.conversion_estimates()) and np.all(policy.conversion_estimates() < high)
    assert low[0, 1] < CONVERSIONS[1] < high[0, 1]

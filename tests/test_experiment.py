import numpy as np
import pytest

from bandit_pricing.experiment import ab_test_sample_size, default_policies, run_experiment

PRICES = [2.0, 2.5, 3.0, 3.5, 4.0]
CONVERSIONS = [0.22, 0.21, 0.20, 0.13, 0.08]  # revenue per visitor 0.44, 0.525, 0.60, 0.455, 0.32


@pytest.fixture(scope="module")
def result():
    return run_experiment(PRICES, CONVERSIONS, default_policies(ab_test_visitors=1000),
                          n_visitors=4000, n_runs=40, seed=7, n_points=50)


def test_result_shapes(result):
    assert result.best_arm == 2
    assert len(result.visitors) == 50 and result.visitors[-1] == 4000
    for r in result.policies.values():
        assert r.regret_mean.shape == (50,)
        assert r.allocation.shape == (50, 5)
        assert np.allclose(r.allocation.sum(axis=1), 1)
        assert np.all(np.diff(r.regret_mean) >= 0)
        assert np.all(r.regret_low <= r.regret_mean + 1e-12) and np.all(r.regret_mean <= r.regret_high + 1e-12)
        assert r.final_recommendation.sum() == pytest.approx(1)


def test_thompson_loses_less_than_ab_test(result):
    lost = {row["policy"]: row["revenue_lost"] for row in result.summary()}
    assert lost["Thompson Sampling"] < lost["A/B test"]


def test_ab_test_regret_grows_linearly_during_test(result):
    ab = result.policies["A/B test"]
    per_visitor = ab.regret_mean[result.visitors <= 1000] / result.visitors[result.visitors <= 1000]
    revenue = np.array(PRICES) * np.array(CONVERSIONS)
    uniform_loss = revenue.max() - revenue.mean()
    assert per_visitor[-1] == pytest.approx(uniform_loss, rel=0.1)


def test_to_dict_is_json_friendly(result):
    import json
    json.dumps(result.to_dict())


def test_ab_sample_size():
    assert ab_test_sample_size(conversion=0.1, relative_effect=0.05) == 56512

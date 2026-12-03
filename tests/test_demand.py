import numpy as np
import pytest

from bandit_pricing.demand import DemandModel


def test_calibration_matches_reference_point():
    model = DemandModel.from_elasticity(ref_price=2.95, ref_conversion=0.1, elasticity=-1.3)
    assert model.conversion(2.95) == pytest.approx(0.1)
    assert model.elasticity(2.95) == pytest.approx(-1.3)


def test_conversion_falls_as_price_rises():
    model = DemandModel.from_elasticity(5.0, 0.2, -0.8)
    conv = model.conversion(np.linspace(1, 20, 50))
    assert np.all(np.diff(conv) < 0)


@pytest.mark.parametrize("elasticity", [-0.5, -1.0, -2.5])
def test_optimal_price_maximises_revenue(elasticity):
    model = DemandModel.from_elasticity(4.0, 0.1, elasticity)
    best = model.optimal_price()
    assert model.elasticity(best) == pytest.approx(-1.0)
    grid = np.linspace(0.1, 30, 3000)
    assert model.expected_revenue(best) >= model.expected_revenue(grid).max() - 1e-9
    if elasticity == -1.0:
        assert best == pytest.approx(4.0)


def test_positive_elasticity_rejected():
    with pytest.raises(ValueError):
        DemandModel.from_elasticity(1.0, 0.1, 0.5)

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from bandit_pricing.catalog import load_catalog

CATALOG = load_catalog()
DOORMAT = "20685"  # easy product: the cheapest price is clearly best


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(db_path=tmp_path / "shop.db", password=None))


def test_shop_listing_hides_the_truth(client):
    products = client.get("/api/products").json()
    assert len(products) == len(CATALOG)
    assert set(products[0]) == {"id", "name", "current_price", "prices"}


def test_visit_then_outcome(client):
    visit = client.post(f"/api/products/{DOORMAT}/visit").json()
    assert visit["price"] in CATALOG[DOORMAT].prices
    assert client.get(f"/api/admin/products/{DOORMAT}").json()["visitors"] == 0  # pending visits don't count

    response = client.post(f"/api/visits/{visit['visit_id']}/outcome", json={"bought": True})
    assert response.status_code == 200 and response.json()["bought"] is True
    state = client.get(f"/api/admin/products/{DOORMAT}").json()
    assert state["visitors"] == 1 and state["purchases"] == 1 and state["revenue"] == visit["price"]

    assert client.post(f"/api/visits/{visit['visit_id']}/outcome", json={"bought": False}).status_code == 409
    assert client.post("/api/visits/999999/outcome", json={"bought": False}).status_code == 404


def test_unknown_product(client):
    assert client.post("/api/products/nope/visit").status_code == 404
    assert client.get("/api/admin/products/nope").status_code == 404


def test_simulate_learns_best_price_and_reset(client):
    state = client.post(f"/api/admin/products/{DOORMAT}/simulate", json={"visitors": 3000, "seed": 1}).json()["state"]
    assert state["visitors"] == 3000
    assert sum(a["shows"] for a in state["arms"]) == 3000
    assert state["verdict"]["status"] == "correct"
    assert state["recommended_price"] == state["product"]["best_price"]
    assert state["revenue_lost"] < state["revenue_lost_ab_test"]
    assert len(state["history"]["visitors"]) == len(state["history"]["revenue_lost"]) <= 120
    assert len(state["beliefs"]["densities"]) == 5

    overview = {row["id"]: row for row in client.get("/api/admin/products").json()}
    assert overview[DOORMAT]["visitors"] == 3000 and overview[DOORMAT]["verdict"]["status"] == "correct"

    state = client.post(f"/api/admin/products/{DOORMAT}/reset").json()
    assert state["visitors"] == 0 and state["verdict"]["status"] == "learning"


def test_evaluate_price(client):
    client.post(f"/api/admin/products/{DOORMAT}/simulate", json={"visitors": 2000, "seed": 2})
    best = CATALOG[DOORMAT].prices[CATALOG[DOORMAT].best_arm]
    result = client.get(f"/api/admin/products/{DOORMAT}/evaluate", params={"price": best}).json()
    assert result["share_of_best"] == pytest.approx(1.0)
    assert result["estimate"]["shows"] > 0

    custom = client.get(f"/api/admin/products/{DOORMAT}/evaluate", params={"price": 6.5}).json()
    assert custom["arm"] is None and custom["estimate"] is None and custom["share_of_best"] < 1
    assert client.get(f"/api/admin/products/{DOORMAT}/evaluate", params={"price": 0}).status_code == 422


def test_password_protects_everything(tmp_path):
    client = TestClient(create_app(db_path=tmp_path / "shop.db", password="s3cret"))
    response = client.get("/api/products")
    assert response.status_code == 401 and response.headers["www-authenticate"].startswith("Basic")
    assert client.get("/api/products", auth=("admin", "wrong")).status_code == 401
    assert client.get("/api/products", auth=("admin", "s3cret")).status_code == 200


def test_compare(client):
    body = {"visitors": 2000, "runs": 10, "ab_test_visitors": 500}
    result = client.post(f"/api/admin/products/{DOORMAT}/compare", json=body).json()
    assert list(result["policies"]) == ["A/B test", "Epsilon-greedy", "UCB1", "Thompson Sampling"]
    assert result["ab_test_visitors"] == 500
    assert result["visitors"][-1] == 2000

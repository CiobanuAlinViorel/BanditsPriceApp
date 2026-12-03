# Bandit pricing app

Dynamic pricing with multi-armed bandits: a simulated online gift shop learns the best price for each product
**while it sells**, and the app compares this with a classic A/B test on **revenue lost during experimentation**.

- **Data**: real products, prices and price sensitivity from UCI Online Retail II (a UK online gift shop, 2009-2011).
- **Engine** (`src/bandit_pricing/`): demand simulator and four strategies: A/B test, epsilon-greedy, UCB1, Thompson Sampling.
- **API** (`api/`, FastAPI + SQLite): the live shop (a Thompson Sampling bandit picks every visitor's price) and admin endpoints.
- **Frontend** (`frontend/`, React + Vite + Recharts): a Shop page and an Admin panel.
- **Notebooks** (`notebooks/`): a learning path from "what is a bandit?" to the final comparison.

## How it works

1. `bandit_pricing.data` cleans ~1M transactions, finds weekly list-price changes for each product and estimates its
   price elasticity (log-log regression, shrunk towards -1 because the raw estimates are noisy). Eight products are
   saved to `data/processed/products.json`.
2. Each product gets a logit demand curve: 10% of visitors buy at the current price (an assumption: the data only
   contains buyers) and the elasticity matches the estimate. The five candidate prices (the bandit's arms) are the
   current price -30%, -15%, 0, +15% and +30%.
3. Simulated visitors buy or leave according to that curve. The bandit only sees buy / leave, never the curve, so the
   admin panel can grade its predicted best price against the truth.

## Setup

Python runs inside **WSL Ubuntu** (the `.venv` was created there), Node runs on Windows.

WSL terminal:

```bash
cd /mnt/c/Users/alinv/Documents/Projects/bandits-price-app
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
```

Windows terminal:

```bash
cd frontend
npm install
```

## Run

1. API, in WSL: `uvicorn api.main:app --reload --reload-dir api --reload-dir src` (interactive docs at http://localhost:8000/docs)
2. Frontend, in Windows: `cd frontend` then `npm run dev`, and open http://localhost:5173

Single-process alternative: run `npm run build` in `frontend/` once; the API then also serves the app at http://localhost:8000.

Exactly like production (needs Docker Desktop running): create a `.env` file containing `APP_PASSWORD=...`, run
`docker compose up --build`, open http://localhost:8000 and log in as `admin`.

The live shop is stored in `data/shop.db`. Use "Reset bandit" in the admin panel to start a product over.

## Deploy

The `Dockerfile` builds the frontend and serves it together with the API on one port (8000, or `$PORT` when a cloud
platform sets it). Set `APP_PASSWORD` (and optionally `APP_USERNAME`, default `admin`) to put the whole app behind a
browser login. Always do this for a public deployment: the admin panel can reset data and start CPU-heavy experiments.

The live shop uses SQLite: run **one** instance, and keep `/data` on persistent storage if the data must survive
restarts.

### Your own server (any Linux VPS)

Push the project to GitHub or GitLab first, then on the server:

```bash
curl -fsSL https://get.docker.com | sh                 # install Docker (once)
git clone <your-repo-url> bandits-price-app && cd bandits-price-app
echo "APP_PASSWORD=choose-a-long-password" > .env
docker compose up -d --build
```

Open `http://<server-ip>:8000` (allow port 8000 in the firewall). The database lives in the `shop-data` Docker volume.
Update with `git pull && docker compose up -d --build`, stop with `docker compose down`.

For a domain with HTTPS, install Caddy on the server, change the port line in `docker-compose.yml` to
`"127.0.0.1:8000:8000"`, point the domain's DNS to the server and put this in `/etc/caddy/Caddyfile` (Caddy gets the
certificate automatically):

```
shop.example.com {
    reverse_proxy 127.0.0.1:8000
}
```

### Cloud (no server to manage)

Any service that runs a Dockerfile works: Render, Railway, Fly.io, Google Cloud Run, Azure Container Apps...
Example with Render: push the project to GitHub, create a **Web Service** from the repository (Render detects the
Dockerfile), add the environment variable `APP_PASSWORD`, and deploy. On free plans the disk is usually temporary, so
the live shop starts empty after each restart or deploy; attach a persistent disk at `/data` to keep it.

Google Cloud Run from the command line:

```bash
gcloud run deploy bandit-shop --source . --region europe-west1 --allow-unauthenticated \
  --max-instances 1 --set-env-vars APP_PASSWORD=choose-a-long-password
```

## Using the app

- **Shop**: "View price" asks the bandit for a price; "Buy" / "Leave" is its feedback. "Simulated customers" sends
  hundreds of virtual visitors at once.
- **Admin panel**: pick a product to see the bandit's predicted best price, how sure it is, and a verdict
  (correct / almost / wrong) against the true best price. "Check a price" grades any price you choose. "Experiment"
  runs many simulated shops to compare the bandits with an A/B test of adjustable length.

## Tests

From the project root in WSL: `python -m pytest`

## Rebuild the product catalog

`python -m bandit_pricing.data` downloads the dataset into `data/raw/` on the first run (about 45 MB, then about two
minutes to convert). `--base-conversion 0.05` changes the assumed conversion rate.

The dataset has no product photos: each product's picture is an illustration in
`frontend/src/assets/products/<stock code>.svg` (160×100). A product without one shows its initials instead.

## Learning path

Open with `jupyter lab` (WSL) and read in order:

1. `01_bandits_from_scratch.ipynb`: the explore/exploit dilemma, A/B test, epsilon-greedy, UCB1, Thompson Sampling, regret.
2. `02_data_to_demand_curves.ipynb`: from raw transactions to price elasticities and simulated customers.
3. `03_bandits_vs_ab_testing.ipynb`: the comparison on the eight real products.

Further reading: *A Tutorial on Thompson Sampling* (Russo et al.) and *Introduction to Multi-Armed Bandits*
(Slivkins), both free on arXiv.

## Results

20,000 visitors per shop, 100 simulated shops per product, averaged over the eight products (notebook 3):

| | A/B test (first 25%) | Epsilon-greedy | UCB1 | Thompson Sampling |
|---|---|---|---|---|
| Revenue lost vs. always charging the best price | 5.6% | 4.0% | 11.0% | **3.0%** |
| Shops that ended with the true best price | 65% | 68% | 75% | **76%** |

## Data and limitations

Chen, D. (2012). Online Retail II. UCI Machine Learning Repository. https://doi.org/10.24432/C5CG6D (CC BY 4.0).

The elasticities come from observational data (prices were not randomised), so they are realistic rather than exact.
The conversion rate is assumed, customers are identical, and demand does not change over time.

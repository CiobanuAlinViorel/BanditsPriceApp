# Agent notes

## Environment
- The Python venv (`.venv`, Python 3.12) was created in **WSL Ubuntu** and only works there. From Git Bash on Windows run:
  `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -- bash -lc "cd /mnt/c/Users/alinv/Documents/Projects/bandits-price-app && <cmd>"`
  (`MSYS_NO_PATHCONV=1` stops Git Bash from rewriting `/mnt/c/...` paths).
- Node/npm are Windows-only: run `npm` in `frontend/` from Windows, not WSL.
- Do not use `pkill -f <pattern>` inside `bash -lc "..."`: the pattern matches the shell's own command line and kills it.

## Verification
- Tests: `.venv/bin/python -m pytest -q` (WSL, project root). `tests/conftest.py` points `BANDIT_DB` at a temp file.
- Frontend: `npm run build` in `frontend/` (Windows).
- Notebooks: `../.venv/bin/jupyter nbconvert --to notebook --execute --inplace <nb>.ipynb` from `notebooks/` (WSL, ~3 min total).
- Dev servers: API `uvicorn api.main:app --host 127.0.0.1 --port 8000 --reload --reload-dir api --reload-dir src` (WSL); `npm run dev` (Windows, proxies `/api` to port 8000).
  Killing the Windows shell leaves Vite's `node.exe` running: check port 5173 and stop that PID.
  Prefix the API with `BANDIT_DB=/tmp/<name>.db` to experiment without touching the real `data/shop.db`.
- Phone layouts (breakpoint 640px): headless Edge ignores `--window-size` below ~500px, so emulate phones over CDP
  (`Emulation.setDeviceMetricsOverride` with `mobile: true`; Node has a global `WebSocket`). Full-page captures can draw
  the Recharts charts blank: scroll and capture the viewport instead.
- Docker image (Docker Desktop is normally off; start it, then stop it again with `docker desktop stop`):
  `APP_PASSWORD=test docker compose -p bandit-test up -d --build`, then `docker compose -p bandit-test down -v` and
  `docker image rm bandit-test-app`. Use `MSYS_NO_PATHCONV=1` for `docker exec` commands with Linux paths.
- `requirements-api.txt` holds only the runtime deps for the image; keep its pins in sync with `requirements.txt`.

## Conventions
- Package code lives in `src/bandit_pricing` (editable install via `pyproject.toml`).
- Raw data in `data/raw/` is gitignored; `data/processed/products.json` is committed. Rebuild with `python -m bandit_pricing.data`.
- Pin new dependencies to versions published at least 7 days ago: `npm install --save-exact --before=<date>`;
  for pip check PyPI upload dates, then `pip freeze --exclude-editable > requirements.txt`.

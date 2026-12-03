"""SQLite storage for the live shop: one row per visitor who was shown a price."""

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

SCHEMA = """
CREATE TABLE IF NOT EXISTS visits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id TEXT NOT NULL,
    arm INTEGER NOT NULL,
    price REAL NOT NULL,
    bought INTEGER,            -- NULL until the visitor buys (1) or leaves (0)
    source TEXT NOT NULL,      -- 'shop' (a person in the browser) or 'simulated'
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_visits_product ON visits (product_id, id);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def _connect(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def add_visit(self, product_id: str, arm: int, price: float, source: str = "shop") -> int:
        with self._connect() as db:
            cursor = db.execute(
                "INSERT INTO visits (product_id, arm, price, source, created_at) VALUES (?, ?, ?, ?, ?)",
                (product_id, arm, price, source, _now()))
            return cursor.lastrowid

    def add_visits(self, product_id: str, arms, prices, bought, source: str = "simulated") -> None:
        now = _now()
        with self._connect() as db:
            db.executemany(
                "INSERT INTO visits (product_id, arm, price, bought, source, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                [(product_id, int(a), float(p), int(b), source, now) for a, p, b in zip(arms, prices, bought)])

    def get_visit(self, visit_id: int) -> dict | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM visits WHERE id = ?", (visit_id,)).fetchone()
        return dict(row) if row else None

    def set_outcome(self, visit_id: int, bought: bool) -> None:
        with self._connect() as db:
            db.execute("UPDATE visits SET bought = ? WHERE id = ?", (int(bought), visit_id))

    def counts(self, product_id: str, n_arms: int) -> tuple[np.ndarray, np.ndarray]:
        """Times each price was shown (with a known outcome) and sales per price."""
        shows, sales = np.zeros(n_arms), np.zeros(n_arms)
        with self._connect() as db:
            rows = db.execute("SELECT arm, COUNT(*), SUM(bought) FROM visits "
                              "WHERE product_id = ? AND bought IS NOT NULL GROUP BY arm", (product_id,)).fetchall()
        for arm, n, s in rows:
            if arm < n_arms:
                shows[arm], sales[arm] = n, s
        return shows, sales

    def history(self, product_id: str) -> tuple[np.ndarray, np.ndarray]:
        """Arm shown and outcome of every finished visit, oldest first."""
        with self._connect() as db:
            rows = db.execute("SELECT arm, bought FROM visits WHERE product_id = ? AND bought IS NOT NULL "
                              "ORDER BY id", (product_id,)).fetchall()
        data = np.array([tuple(r) for r in rows], dtype=int).reshape(-1, 2)
        return data[:, 0], data[:, 1]

    def reset(self, product_id: str) -> None:
        with self._connect() as db:
            db.execute("DELETE FROM visits WHERE product_id = ?", (product_id,))

"""Demo mode: fictional data in its own file, public reads, gated writes."""
from __future__ import annotations

import pytest

from app import demo


@pytest.fixture
def demo_client(tmp_path, monkeypatch):
    monkeypatch.setenv("PORTFOLIO_DB", str(tmp_path / "real.db"))
    monkeypatch.delenv("ENABLE_CRON", raising=False)
    monkeypatch.setenv("API_TOKEN", "sekret")
    monkeypatch.setenv("DEMO_MODE", "1")

    from app.app_factory import create_app
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client(), tmp_path


def test_demo_uses_its_own_file(demo_client):
    _, tmp_path = demo_client
    assert (tmp_path / "demo.db").exists()
    assert not (tmp_path / "real.db").exists()


def test_seeded_and_readable_without_token(demo_client):
    client, _ = demo_client
    holdings = client.get("/api/holdings").get_json()
    assert len(holdings) == len(demo.POSITIONS)
    assert all(h["last_price"] and h["avg_cost"] for h in holdings)
    assert len(client.get("/api/advice").get_json()) == len(demo.ADVICE)
    assert len(client.get("/api/watchlist").get_json()) == len(demo.WATCHLIST)
    assert len(client.get("/api/pnl/history?limit=365").get_json()) == 30
    pool = client.get("/api/pool").get_json()
    assert pool["principal_cny"] == sum(d[0] for d in demo.DEPOSITS)
    assert 0 < pool["cash_remaining_cny"] < pool["principal_cny"] * 0.25


def test_seed_is_idempotent(demo_client):
    client, _ = demo_client
    demo.seed()
    assert len(client.get("/api/holdings").get_json()) == len(demo.POSITIONS)
    assert len(client.get("/api/advice").get_json()) == len(demo.ADVICE)


def test_writes_still_need_the_token(demo_client):
    client, _ = demo_client
    watch = {"symbol": "AMD", "name": "AMD", "market": "us", "currency": "USD"}
    assert client.post("/api/watchlist", json=watch).status_code == 401
    assert client.delete("/api/holdings/1").status_code == 401
    assert client.post("/api/advice", json={"title": "x", "body": "y"}).status_code == 401


def test_reprices_once_around_live_quotes(demo_client):
    client, _ = demo_client
    from app.db import get_conn

    demo.reprice()  # no live quotes yet -> nothing changes
    before = {h["symbol"]: h for h in client.get("/api/holdings").get_json()}
    with get_conn() as conn:
        conn.execute("UPDATE holdings SET last_price = last_price * 2, last_price_at = '2026-01-01T00:00:00Z'")
        conn.commit()
    demo.reprice()
    after = {h["symbol"]: h for h in client.get("/api/holdings").get_json()}

    factor = {p[0]: p[5] for p in demo.POSITIONS}
    for sym, h in after.items():
        assert h["last_price"] == pytest.approx(before[sym]["last_price"] * 2)
        assert h["avg_cost"] == pytest.approx(h["last_price"] * factor[sym], rel=1e-3)
        assert h["last_price_at"] == "2026-01-01T00:00:00Z"
    # Position sizes follow the target value, so doubling the price roughly halves the quantity.
    assert after["NVDA"]["quantity"] < before["NVDA"]["quantity"]

    with get_conn() as conn:
        conn.execute("UPDATE holdings SET last_price = last_price * 3")
        conn.commit()
    demo.reprice()  # already done once -> costs stay put
    again = {h["symbol"]: h for h in client.get("/api/holdings").get_json()}
    assert again["NVDA"]["avg_cost"] == after["NVDA"]["avg_cost"]

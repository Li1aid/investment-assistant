"""AI advice feed: the agent posts notes, the dashboard lists them."""
from __future__ import annotations

NOTE = {"category": "Risk", "symbol": "NVDA", "title": "Too big", "body": "Trim it."}


def test_empty_feed(client):
    assert client.get("/api/advice").get_json() == []


def test_post_then_list(client):
    assert client.post("/api/advice", json=NOTE).status_code == 201
    client.post("/api/advice", json={**NOTE, "title": "Older", "advice_date": "2020-01-01"})
    rows = client.get("/api/advice").get_json()
    assert [r["title"] for r in rows] == ["Too big", "Older"]
    assert rows[0]["category"] == "Risk" and rows[0]["symbol"] == "NVDA"


def test_title_and_body_required(client):
    assert client.post("/api/advice", json={"title": "No body"}).status_code == 400
    assert client.post("/api/advice", json={"body": "No title"}).status_code == 400

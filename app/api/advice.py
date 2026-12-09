"""AI advice feed.

Short notes about the portfolio. Whatever writes them (a scheduled agent,
a script) posts them here; the dashboard lists the latest ones.
"""
from __future__ import annotations

from datetime import date

from flask import Blueprint, jsonify, request

from ..db import execute, query_all

bp = Blueprint("advice", __name__, url_prefix="/api/advice")


@bp.get("")
def list_advice():
    return jsonify(query_all(
        """SELECT id, advice_date, category, symbol, title, body
           FROM ai_advice
           ORDER BY advice_date DESC, id LIMIT 50"""
    ))


@bp.post("")
def add_advice():
    d = request.get_json(silent=True) or {}
    title = (d.get("title") or "").strip()
    body = (d.get("body") or "").strip()
    if not title or not body:
        return jsonify(error="title and body required"), 400
    new_id = execute(
        "INSERT INTO ai_advice (advice_date, category, symbol, title, body) VALUES (?, ?, ?, ?, ?)",
        (d.get("advice_date") or date.today().isoformat(),
         (d.get("category") or "Note").strip(), d.get("symbol") or None, title, body),
    )
    return jsonify(ok=True, id=new_id), 201

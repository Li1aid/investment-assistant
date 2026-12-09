"""Fictional demo portfolio.

With DEMO_MODE on (the default) the app runs on demo.db next to the real
database, so real data is never touched. Positions are sized from a target
CNY value and costed at a fraction of the current quote, so the page reads
sensibly whatever the market is doing: seeded once with fallback prices,
then re-priced once after the first live refresh.
"""
from __future__ import annotations

import random
import sys
from datetime import date, timedelta

from .db import demo_mode, get_conn

# symbol, name, market, currency, target value (CNY), cost / price, fallback price, lot, bought N days ago
POSITIONS = [
    ("NVDA", "NVIDIA", "us", "USD", 150_000, 0.72, 180.0, 1, 210),
    ("MSFT", "Microsoft", "us", "USD", 90_000, 0.91, 480.0, 1, 160),
    ("GOOGL", "Alphabet", "us", "USD", 70_000, 0.84, 300.0, 1, 120),
    ("00700", "Tencent Holdings", "hk", "HKD", 70_000, 0.88, 600.0, 100, 190),
    ("09988", "Alibaba Group", "hk", "HKD", 40_000, 1.09, 150.0, 100, 75),
    ("510300", "CSI 300 ETF", "cn_a", "CNY", 60_000, 0.95, 4.6, 100, 140),
    ("518880", "Gold ETF", "cn_a", "CNY", 30_000, 0.81, 9.5, 100, 230),
    ("POCKET-IOO", "Global 100 (IOO.AX)", "asx_pocket", "AUD", 30_000, 0.93, 180.0, 1, 100),
    ("POCKET-NDQ", "Nasdaq 100 (NDQ.AX)", "asx_pocket", "AUD", 20_000, 1.04, 55.0, 1, 45),
]

# symbol, name, market, currency, priority band, notes
WATCHLIST = [
    ("TSM", "TSMC", "us", "USD", 3, "Waiting for a pullback"),
    ("ASML", "ASML Holding", "us", "USD", 2, "Starter size only"),
    ("AMZN", "Amazon", "us", "USD", 5, None),
    ("03690", "Meituan", "hk", "HKD", 4, "Margin pressure"),
    ("01810", "Xiaomi", "hk", "HKD", 3, None),
    ("159915", "ChiNext ETF", "cn_a", "CNY", 6, "Extended"),
]

# amount (CNY), note, deposited N days ago
DEPOSITS = [
    (300_000, "Initial transfer", 240),
    (120_000, "Savings top-up", 170),
    (80_000, "Bonus", 110),
    (40_000, "Savings top-up", 50),
]

FALLBACK_FX = {"AUDCNY": 4.70, "USDCNY": 7.10, "HKDCNY": 0.91, "CNYAUD": 0.2128}

# written N days ago, category, symbol, title, body
ADVICE = [
    (0, "Risk", "NVDA", "NVIDIA is over a quarter of the pool",
     "It is the largest position by a wide margin, so one bad earnings day "
     "moves the whole portfolio. Trim into strength before adding anywhere else."),
    (0, "Rebalance", None, "More than half of the portfolio is US tech",
     "NVIDIA, Microsoft and Alphabet move together on the same news. New money "
     "does more work in the Hong Kong or A-share positions."),
    (1, "Cash", None, "Enough cash for one more position",
     "Roughly a tenth of the pool is still undeployed. That covers one new "
     "starter position without selling anything."),
    (2, "FX", "POCKET-IOO", "Read the ASX positions in AUD",
     "They are your only AUD exposure. Their CNY value moves with the exchange "
     "rate as much as with the ETFs themselves."),
    (4, "Watchlist", "TSM", "TSMC has been a candidate for a month",
     "The rating has not changed since it was added. Set an entry level or take "
     "it off the list."),
]


def _write_positions(conn, quotes: dict[str, tuple]) -> None:
    """(Re)write holdings, their buy trades and the P&L calendar.

    `quotes` maps symbol -> (last, prev_close, fetched_at); symbols without
    one fall back to the static price.
    """
    fx = {r["pair"]: r["rate"] for r in conn.execute("SELECT pair, rate FROM fx_rates")}
    rng = random.Random(7)
    today = date.today()
    for table in ("holdings", "transactions", "daily_pnl"):
        conn.execute(f"DELETE FROM {table}")

    value = {"CNY": 0.0, "AUD": 0.0, "USD": 0.0}
    for sym, name, market, ccy, target, factor, fallback, lot, days in POSITIONS:
        last, prev, at = quotes.get(sym) or (fallback, round(fallback / (1 + rng.uniform(-0.012, 0.015)), 4), None)
        rate = 1.0 if ccy == "CNY" else fx[f"{ccy}CNY"]
        qty = max(lot, round(target / rate / last / lot) * lot)
        cost = round(last * factor, 4)
        conn.execute(
            """INSERT INTO holdings (symbol, name, market, currency, quantity, avg_cost,
                                     last_price, prev_close, last_price_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (sym, name, market, ccy, qty, cost, last, prev, at),
        )
        conn.execute(
            """INSERT INTO transactions (trade_date, symbol, name, market, side, quantity, price, currency)
               VALUES (?, ?, ?, ?, 'buy', ?, ?, ?)""",
            ((today - timedelta(days=days)).isoformat(), sym, name, market, qty, cost, ccy),
        )
        if ccy in value:
            value[ccy] += qty * last

    day, written = today, 0
    while written < 30:
        day -= timedelta(days=1)
        if day.weekday() >= 5:
            continue
        pct = {c: rng.gauss(0.08, 0.9) for c in value}
        conn.execute(
            """INSERT INTO daily_pnl (pnl_date, market_value_cny, market_value_aud, market_value_usd,
                                      pnl_cny, pnl_aud, pnl_usd, pnl_pct_cny, pnl_pct_aud, pnl_pct_usd)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (day.isoformat(), value["CNY"], value["AUD"], value["USD"],
             *(round(value[c] * pct[c] / 100, 2) for c in ("CNY", "AUD", "USD")),
             *(round(pct[c], 2) for c in ("CNY", "AUD", "USD"))),
        )
        written += 1


def seed() -> None:
    """Fill an empty demo database. No-op once it has holdings."""
    today = date.today()
    with get_conn() as conn:
        if conn.execute("SELECT COUNT(*) FROM holdings").fetchone()[0]:
            return
        for pair, rate in FALLBACK_FX.items():
            conn.execute(
                "INSERT OR IGNORE INTO fx_rates (pair, rate, fetched_at) VALUES (?, ?, 'demo')",
                (pair, rate),
            )
        _write_positions(conn, {})
        for sym, name, market, ccy, band, notes in WATCHLIST:
            conn.execute(
                """INSERT INTO watchlist (symbol, name, market, currency, priority_band, notes)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (sym, name, market, ccy, band, notes),
            )
        for amount, note, days in DEPOSITS:
            conn.execute(
                "INSERT INTO pool_transactions (currency, amount, note, tx_date) VALUES ('CNY', ?, ?, ?)",
                (amount, note, (today - timedelta(days=days)).isoformat()),
            )
        for days, category, symbol, title, body in ADVICE:
            conn.execute(
                "INSERT INTO ai_advice (advice_date, category, symbol, title, body) VALUES (?, ?, ?, ?, ?)",
                ((today - timedelta(days=days)).isoformat(), category, symbol, title, body),
            )
        conn.commit()


def reprice() -> None:
    """Called after each price refresh. Once every position has a live quote,
    re-size the portfolio around those quotes and stop."""
    if not demo_mode():
        return
    try:
        with get_conn() as conn:
            if conn.execute("PRAGMA user_version").fetchone()[0]:
                return
            quotes = {
                r["symbol"]: (r["last_price"], r["prev_close"], r["last_price_at"])
                for r in conn.execute(
                    "SELECT symbol, last_price, prev_close, last_price_at FROM holdings "
                    "WHERE last_price_at IS NOT NULL AND last_price > 0"
                )
            }
            if any(p[0] not in quotes for p in POSITIONS):
                return
            _write_positions(conn, quotes)
            conn.execute("PRAGMA user_version = 1")
            conn.commit()
    except Exception as e:
        print(f"[demo] reprice failed: {e}", file=sys.stderr)

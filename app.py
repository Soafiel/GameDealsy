import csv
import io
import os
from flask import Flask, Response, jsonify, render_template, request
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
import requests

import aliases, db, fx, llm
from config import CACHE_MINUTES
from collectors import cheapshark, currency, games

app = Flask(__name__)
limiter = Limiter(get_remote_address, app=app, default_limits=["150 per minute"])
db.init_db()


def _upsert_store(conn, name: str, is_keyshop: bool) -> int:
    row = conn.execute("SELECT id FROM stores WHERE lower(name) = lower(?)", (name,)).fetchone()
    if row:
        return row["id"]
    cur = conn.execute("INSERT INTO stores(name, is_keyshop) VALUES (?, ?)", (name, int(is_keyshop)))
    return cur.lastrowid


def save_offers(conn, game: dict, offers: list[dict]):
    conn.execute("INSERT OR REPLACE INTO games(id, title, thumb) VALUES (?, ?, ?)",
                 (game["id"], game["title"], game.get("thumb")))
    for o in offers:
        sid = _upsert_store(conn, o["store"], o.get("is_keyshop", False))
        conn.execute(
            "INSERT INTO prices(game_id, store_id, price, retail_price, savings, url) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (game["id"], sid, o["price"], o["retail_price"], o["savings"], o.get("url")),
        )


def latest_prices(conn, game_id: str):
    return conn.execute("""
        SELECT s.name AS store, s.is_keyshop, p.price, p.retail_price, p.savings, p.url
        FROM prices p JOIN stores s ON s.id = p.store_id
        WHERE p.game_id = ? AND p.fetched_at = (
            SELECT MAX(fetched_at) FROM prices WHERE game_id = ?)
        ORDER BY p.price ASC""", (game_id, game_id)).fetchall()


def price_history_series(conn, game_id: str) -> tuple[list[dict], float | None]:
    rows = conn.execute("""
        SELECT p.fetched_at AS ts, MIN(p.price) AS min_price, s.name AS store
        FROM prices p JOIN stores s ON s.id = p.store_id
        WHERE p.game_id = ?
        GROUP BY p.fetched_at
        ORDER BY p.fetched_at ASC
        LIMIT 25
    """, (game_id,)).fetchall()
    points = [{"ts": r["ts"], "price": round(float(r["min_price"]), 2), "store": r["store"]} for r in rows]
    low_row = conn.execute("SELECT MIN(price) AS low FROM prices WHERE game_id = ?", (game_id,)).fetchone()
    hist_low = round(float(low_row["low"]), 2) if low_row and low_row["low"] is not None else None
    return points, hist_low


def is_fresh(conn, game_id: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM prices WHERE game_id = ? AND fetched_at > datetime('now', ?)",
        (game_id, f"-{CACHE_MINUTES} minutes")).fetchone() is not None


def record_search(q: str, kind: str):
    with db.get_conn() as conn:
        conn.execute("DELETE FROM searches WHERE lower(query) = lower(?) AND kind = ?", (q, kind))
        conn.execute("INSERT INTO searches(query, kind) VALUES (?, ?)", (q, kind))


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/hot-deals")
def api_hot_deals():
    try:
        deals = cheapshark.fetch_hot_deals(limit=8)
        out = []
        for d in deals:
            sale_pln, _, _ = fx.to_pln(d["sale_usd"], "USD")
            norm_pln, _, _ = fx.to_pln(d["normal_usd"], "USD")
            out.append({
                "id": d["id"],
                "title": d["title"],
                "thumb": d["thumb"],
                "store": d["store"],
                "price": sale_pln,
                "retail_price": norm_pln,
                "savings": d["savings"],
            })
        return jsonify({"deals": out})
    except Exception as e:
        app.logger.warning("Błąd pobierania hot deals: %r", e)
        return jsonify({"deals": []})


def run_search(q: str, kind: str):
    if kind == "currency":
        return currency.search(q)
    hits = cheapshark.search(q)
    for h in hits:
        h["cheapest"], _, _ = fx.to_pln(h["cheapest"], "USD")
    return hits


@app.route("/api/search")
@limiter.limit("40 per minute")
def api_search():
    q = request.args.get("q", "").strip()
    kind = request.args.get("kind", "games")
    if len(q) < 2 or len(q) > 80:
        return jsonify({
            "hits": [],
            "currency": "PLN",
            "searched_as": None,
            "suggestion": None,
            "suggestions": [],
            "suggestion_source": "",
        })

    expanded = aliases.expand(q)
    suggestions: list[str] = []
    suggestion_source = ""
    try:
        hits = run_search(expanded, kind)
        if not hits:
            raw_candidates, suggestion_source = llm.suggest(q, kind)
            verified_candidates: list[str] = []
            for cand in raw_candidates:
                if cand.lower() in (q.lower(), expanded.lower()):
                    continue
                if run_search(cand, kind):
                    verified_candidates.append(cand)
            suggestions = verified_candidates if verified_candidates else raw_candidates
    except requests.RequestException as e:
        app.logger.error("Błąd wyszukiwania: %r", e)
        return jsonify({"error": "Źródło danych chwilowo niedostępne"}), 502

    if hits:
        record_search(q, kind)

    return jsonify({
        "hits": hits,
        "currency": "PLN",
        "searched_as": expanded if expanded.lower() != q.lower() else None,
        "suggestion": suggestions[0] if suggestions else None,
        "suggestions": suggestions,
        "suggestion_source": suggestion_source,
    })


@app.route("/api/item/<path:item_id>")
@limiter.limit("30 per minute")
def api_item(item_id: str):
    is_cur = item_id.startswith("cur:")
    kind = "currency" if is_cur else "games"
    force_refresh = request.args.get("refresh") == "1"

    try:
        with db.get_conn() as conn:
            if force_refresh or not is_fresh(conn, item_id):
                game, offers = (
                    currency.fetch_live_offers(item_id)
                    if is_cur
                    else games.fetch_all_game_offers(item_id)
                )
                if game and offers:
                    verified_offers, _ = llm.verify_offers(game["title"], kind, offers)
                    save_offers(conn, game, verified_offers)

            game_row = conn.execute("SELECT * FROM games WHERE id = ?", (item_id,)).fetchone()
            rows = latest_prices(conn, item_id)
            history_points, historical_low = price_history_series(conn, item_id)
            watch_row = conn.execute("SELECT * FROM watchlist WHERE game_id = ?", (item_id,)).fetchone()
    except requests.RequestException as e:
        app.logger.error("Błąd pobierania ofert: %r", e)
        return jsonify({"error": "Nie udało się pobrać aktualnych cen"}), 502

    raw_prices = [
        {
            "store": r["store"],
            "is_keyshop": bool(r["is_keyshop"]),
            "price": r["price"],
            "retail_price": r["retail_price"],
            "savings": r["savings"],
            "url": r["url"],
        }
        for r in rows
    ]

    if raw_prices:
        with db.get_conn() as conn:
            conn.execute("UPDATE watchlist SET last_price = ? WHERE game_id = ?", (raw_prices[0]["price"], item_id))

    title = game_row["title"] if game_row else item_id
    verified_prices, verification_meta = llm.verify_offers(title, kind, raw_prices)
    _, fx_date = fx.get_rates()

    units = currency.PRODUCTS[item_id]["amount"] if is_cur and item_id in currency.PRODUCTS else None
    for p in verified_prices:
        p["per_100"] = currency.unit_price_per_100(p["price"], units) if units else None

    return jsonify({
        "game": dict(game_row) if game_row else None,
        "kind": kind,
        "units": units,
        "prices": verified_prices,
        "history": history_points,
        "historical_low": historical_low,
        "watched": dict(watch_row) if watch_row else None,
        "currency": "PLN",
        "fx_date": fx_date,
        "verification": verification_meta,
    })


@app.route("/api/export/<path:item_id>")
def api_export(item_id: str):
    fmt = request.args.get("format", "csv").lower()
    with db.get_conn() as conn:
        game_row = conn.execute("SELECT * FROM games WHERE id = ?", (item_id,)).fetchone()
        rows = latest_prices(conn, item_id)

    title = game_row["title"] if game_row else item_id
    items = [
        {
            "product": title,
            "store": r["store"],
            "type": "keyshop" if r["is_keyshop"] else "official",
            "price_pln": round(float(r["price"]), 2),
            "retail_pln": round(float(r["retail_price"]), 2),
            "savings_pct": round(float(r["savings"])),
            "url": r["url"] or "",
        }
        for r in rows
    ]

    if fmt == "json":
        return jsonify({"product": title, "item_id": item_id, "offers": items})

    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=["product", "store", "type", "price_pln", "retail_pln", "savings_pct", "url"], delimiter=";")
    writer.writeheader()
    writer.writerows(items)
    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in title)[:40]
    return Response(
        buf.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="ceny_{safe_name}.csv"'},
    )


@app.route("/api/watchlist", methods=["GET", "POST", "DELETE"])
def api_watchlist():
    with db.get_conn() as conn:
        if request.method == "POST":
            data = request.get_json(force=True) or {}
            gid = str(data.get("game_id", "")).strip()
            title = str(data.get("title", "")).strip()
            kind = str(data.get("kind", "games")).strip()
            target = float(data.get("target_price", 0))
            last_p = data.get("last_price")
            if not gid or not title or target <= 0:
                return jsonify({"error": "Nieprawidłowe dane alertu"}), 400
            conn.execute(
                "INSERT OR REPLACE INTO watchlist(game_id, title, kind, target_price, last_price) VALUES (?, ?, ?, ?, ?)",
                (gid, title, kind, round(target, 2), float(last_p) if last_p is not None else None),
            )
        elif request.method == "DELETE":
            gid = request.args.get("game_id", "").strip()
            if gid:
                conn.execute("DELETE FROM watchlist WHERE game_id = ?", (gid,))
            else:
                conn.execute("DELETE FROM watchlist")

        rows = conn.execute("SELECT * FROM watchlist ORDER BY created_at DESC").fetchall()
        out = []
        for r in rows:
            item = dict(r)
            item["triggered"] = (
                item["last_price"] is not None and float(item["last_price"]) <= float(item["target_price"])
            )
            out.append(item)
        return jsonify(out)


@app.route("/api/history", methods=["GET", "DELETE"])
def api_history():
    with db.get_conn() as conn:
        if request.method == "DELETE":
            conn.execute("DELETE FROM searches")
            return jsonify([])
        rows = conn.execute("SELECT query, kind FROM searches ORDER BY id DESC LIMIT 12").fetchall()
    return jsonify([dict(r) for r in rows])


if __name__ == "__main__":
    app.run(debug=os.getenv("FLASK_DEBUG") == "1")

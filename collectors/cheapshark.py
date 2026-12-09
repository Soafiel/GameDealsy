import time
import requests
from config import CHEAPSHARK_URL, REDIRECT_URL

TIMEOUT = 12
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; GameDealsComparator/1.0)"}
_stores_cache = {"map": {}, "ts": 0.0}
_hot_cache = {"items": [], "ts": 0.0}


def _get(path, **params):
    r = requests.get(f"{CHEAPSHARK_URL}/{path}", params=params, headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


def get_store_map() -> dict[str, str]:
    now = time.time()
    if _stores_cache["map"] and now - _stores_cache["ts"] < 3600:
        return _stores_cache["map"]
    stores = _get("stores")
    smap = {str(s["storeID"]): s["storeName"] for s in stores}
    _stores_cache.update(map=smap, ts=now)
    return smap


def fetch_stores():
    return [{"id": int(s["storeID"]), "name": s["storeName"]}
            for s in _get("stores") if s.get("isActive") == 1]


def search(query, limit=20):
    return [{"id": g["gameID"], "title": g["external"], "thumb": g.get("thumb"),
             "cheapest": float(g["cheapest"])}
            for g in _get("games", title=query, limit=limit)]


def fetch_hot_deals(limit=10) -> list[dict]:
    now = time.time()
    if _hot_cache["items"] and now - _hot_cache["ts"] < 900:
        return _hot_cache["items"]
    try:
        smap = get_store_map()
    except Exception:
        smap = {}
    raw = _get("deals", sortBy="Savings", lowerPrice="1", upperPrice="45", pageSize=limit * 2)
    seen = set()
    out = []
    for d in raw:
        gid = str(d.get("gameID", ""))
        if not gid or gid in seen:
            continue
        seen.add(gid)
        sid = str(d.get("storeID", ""))
        out.append({
            "id": gid,
            "title": d.get("title", ""),
            "thumb": d.get("thumb"),
            "store": smap.get(sid, f"Sklep #{sid}"),
            "sale_usd": float(d.get("salePrice", 0)),
            "normal_usd": float(d.get("normalPrice", 0)),
            "savings": round(float(d.get("savings", 0))),
        })
        if len(out) >= limit:
            break
    _hot_cache.update(items=out, ts=now)
    return out


def fetch_prices(game_id):
    data = _get("games", id=game_id)
    game = {"id": game_id, "title": data["info"]["title"], "thumb": data["info"].get("thumb")}
    deals = [{"store_id": int(d["storeID"]), "price": float(d["price"]),
              "retail_price": float(d["retailPrice"]), "savings": float(d["savings"]),
              "deal_id": d["dealID"], "url": REDIRECT_URL + d["dealID"]}
             for d in data["deals"]]
    return game, deals

from concurrent.futures import ThreadPoolExecutor
import requests
from config import CHEAPSHARK_URL, REDIRECT_URL
from collectors import aggregator, cheapshark
import fx

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; GameDealsComparator/1.0)"}


def _fetch_cheapshark_game(game_id: str) -> tuple[dict | None, list[dict], str | None]:
    r = requests.get(f"{CHEAPSHARK_URL}/games", params={"id": game_id}, headers=HEADERS, timeout=12)
    r.raise_for_status()
    data = r.json()
    info = data.get("info", {})
    steam_id = info.get("steamAppID")
    title = info.get("title", "Nieznana gra")
    game = {"id": game_id, "title": title, "thumb": info.get("thumb")}

    try:
        store_map = cheapshark.get_store_map()
    except Exception:
        store_map = {}

    offers = []
    for d in data.get("deals", []):
        sid = str(d["storeID"])
        sname = store_map.get(sid, f"Sklep #{sid}")
        price_pln, _, _ = fx.to_pln(float(d["price"]), "USD")
        retail_pln, _, _ = fx.to_pln(float(d["retailPrice"]), "USD")
        offers.append({
            "store": sname,
            "raw_title": title,
            "is_keyshop": aggregator.is_keyshop(sname),
            "price": price_pln,
            "retail_price": retail_pln,
            "savings": round(float(d.get("savings", 0))),
            "url": f"{REDIRECT_URL}{d['dealID']}" if d.get("dealID") else aggregator.build_store_url(sname, title),
        })
    return game, offers, steam_id


def fetch_all_game_offers(game_id: str) -> tuple[dict | None, list[dict]]:
    game, cs_offers, steam_id = _fetch_cheapshark_game(game_id)
    all_offers = list(cs_offers)
    title = game["title"] if game else ""
    ref_retail = max((o["retail_price"] for o in cs_offers), default=None)

    with ThreadPoolExecutor(max_workers=4) as ex:
        futures = [
            ex.submit(aggregator.fetch_itad_offers, title, None),
            ex.submit(aggregator.fetch_ggdeals_by_steam_id, steam_id, title),
            ex.submit(aggregator.fetch_cffi_aggregators, [title], None),
            ex.submit(aggregator.fetch_playwright_offers, [title], None),
        ]
        for fut in futures:
            try:
                all_offers.extend(fut.result(timeout=16))
            except Exception:
                pass

    sorted_offers = aggregator.merge_best_by_store(all_offers, ref_retail_pln=ref_retail)
    return game, sorted_offers

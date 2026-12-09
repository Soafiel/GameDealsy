import html
import logging
import os
import re
from urllib.parse import quote_plus
from curl_cffi import requests as cffi_requests
import requests
import fx

log = logging.getLogger(__name__)
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"}

STORE_SEARCH_URLS = {
    "eneba": "https://www.eneba.com/pl/store/all?text={q}",
    "kinguin": "https://www.kinguin.net/listing?phrase={q}",
    "gamivo": "https://www.gamivo.com/search/{q}",
    "g2a": "https://www.g2a.com/search?query={q}",
    "cdkeys": "https://www.cdkeys.com/catalogsearch/result/?q={q}",
    "loaded": "https://www.loaded.com/catalogsearch/result/?q={q}",
    "instant gaming": "https://www.instant-gaming.com/en/search/?q={q}",
    "hrk": "https://www.hrkgame.com/en/games/products/?search={q}",
    "driffle": "https://driffle.com/search?q={q}",
    "difmark": "https://difmark.com/en/search?q={q}",
    "yuplay": "https://www.yuplay.com/products/?search={q}",
    "gg.deals": "https://gg.deals/games/?title={q}",
    "allkeyshop": "https://www.allkeyshop.com/blog/catalogue/search-{slug}/",
}

OFFICIAL_STORES = (
    "steam", "gog", "epic", "ubisoft", "ea app", "origin", "battlenet", "battle.net",
    "humble", "fanatical", "greenmangaming", "gamesplanet", "gamersgate", "voidu",
    "2game", "wingamestore", "indiegala", "dlgamer", "microsoft", "xbox", "playstation",
    "nintendo", "riot", "oficjalny",
)

BANNED_WORDS = ("account", "konto", "shared", "offline", "random", "dlc", "skin", "steam altergift")


def is_keyshop(store_name: str) -> bool:
    low = store_name.lower()
    if any(o in low for o in OFFICIAL_STORES):
        return False
    return True


def build_store_url(store_name: str, query: str) -> str:
    low = store_name.lower()
    encoded = quote_plus(query)
    slug = re.sub(r"[^a-z0-9]+", "-", query.lower()).strip("-")
    for key, tpl in STORE_SEARCH_URLS.items():
        if key in low:
            return tpl.format(q=encoded, slug=slug)
    return f"https://www.google.com/search?q={quote_plus(store_name + ' ' + query)}"


def fetch_itad_offers(title: str, expected_number: str | None = None) -> list[dict]:
    itad_key = os.environ.get("ITAD_API_KEY", "").strip()
    if not itad_key or not title:
        return []
    try:
        search_res = requests.get(
            "https://api.isthereanydeal.com/games/search/v1",
            params={"key": itad_key, "title": title, "results": 5},
            headers=HEADERS,
            timeout=8,
        ).json()
        game_ids = []
        for g in search_res if isinstance(search_res, list) else []:
            g_title = g.get("title", "")
            low = g_title.lower()
            if any(b in low for b in BANNED_WORDS):
                continue
            if expected_number and expected_number not in re.findall(r"\b\d+\b", low):
                continue
            if g.get("id"):
                game_ids.append(g["id"])
        if not game_ids:
            lookup = requests.get(
                "https://api.isthereanydeal.com/games/lookup/v1",
                params={"key": itad_key, "title": title},
                headers=HEADERS,
                timeout=8,
            ).json()
            gid = lookup.get("game", {}).get("id")
            if gid:
                game_ids.append(gid)
        if not game_ids:
            return []

        prices_res = requests.post(
            "https://api.isthereanydeal.com/games/prices/v2",
            params={"key": itad_key, "country": "PL"},
            json=game_ids[:3],
            headers=HEADERS,
            timeout=9,
        ).json()

        offers = []
        for item in prices_res if isinstance(prices_res, list) else []:
            for deal in item.get("deals", []):
                sname = deal.get("shop", {}).get("name", "")
                if not sname:
                    continue
                price_pln, _, _ = fx.to_pln(float(deal["price"]["amount"]), deal["price"]["currency"])
                reg_pln, _, _ = fx.to_pln(float(deal["regular"]["amount"]), deal["regular"]["currency"])
                offers.append({
                    "store": sname,
                    "raw_title": title,
                    "is_keyshop": is_keyshop(sname),
                    "price": price_pln,
                    "retail_price": reg_pln,
                    "savings": int(deal.get("cut", 0)),
                    "url": deal.get("url") or build_store_url(sname, title),
                })
        return offers
    except Exception:
        return []


def fetch_ggdeals_by_steam_id(steam_app_id: str | None, title: str) -> list[dict]:
    gg_key = os.environ.get("GGDEALS_API_KEY", "").strip()
    if not gg_key or not steam_app_id:
        return []
    try:
        res = requests.get(
            "https://api.gg.deals/v1/prices/by-steam-app-id/",
            params={"key": gg_key, "ids": steam_app_id, "region": "pl"},
            headers=HEADERS,
            timeout=8,
        ).json()
        game_data = res.get("data", {}).get(str(steam_app_id), {})
        prices = game_data.get("prices", {})
        url = game_data.get("url") or build_store_url("gg.deals", title)
        offers = []
        if prices.get("currentRetail"):
            offers.append({
                "store": "GG.deals (Najtańszy oficjalny)",
                "raw_title": title,
                "is_keyshop": False,
                "price": float(prices["currentRetail"]),
                "retail_price": float(prices.get("historicalRetail") or prices["currentRetail"]),
                "savings": 0,
                "url": url,
            })
        if prices.get("currentKeyshops"):
            offers.append({
                "store": "GG.deals (Najtańszy keyshop)",
                "raw_title": title,
                "is_keyshop": True,
                "price": float(prices["currentKeyshops"]),
                "retail_price": float(prices.get("currentRetail") or prices["currentKeyshops"]),
                "savings": 0,
                "url": url,
            })
        return offers
    except Exception:
        return []


def fetch_playwright_offers(queries: list[str], expected_number: str | None = None) -> list[dict]:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return []

    offers: list[dict] = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent=HEADERS["User-Agent"],
                locale="pl-PL",
                viewport={"width": 1280, "height": 800},
            )
            page = context.new_page()
            for q in queries[:2]:
                search_url = f"https://gg.deals/games/?title={quote_plus(q)}"
                page.goto(search_url, wait_until="domcontentloaded", timeout=14000)
                page.wait_for_timeout(1500)
                hrefs = page.eval_on_selector_all(
                    "a.full-link",
                    "els => els.map(e => e.getAttribute('href')).filter(Boolean)",
                )
                target = None
                for h in hrefs:
                    if expected_number and expected_number not in re.findall(r"\d+", h):
                        continue
                    target = "https://gg.deals" + h if h.startswith("/") else h
                    break
                if not target:
                    continue
                page.goto(target, wait_until="domcontentloaded", timeout=14000)
                page.wait_for_timeout(2000)
                items = page.eval_on_selector_all(
                    "[data-shop-name]",
                    """els => els.map(e => ({
                        store: e.getAttribute('data-shop-name') || '',
                        price: e.getAttribute('data-price-value') || '',
                        title: e.getAttribute('data-title') || ''
                    }))""",
                )
                for it in items:
                    sname = (it.get("store") or "").strip()
                    raw_p = (it.get("price") or "").replace(",", ".").strip()
                    raw_t = (it.get("title") or q).strip()
                    if not sname or not raw_p:
                        continue
                    if any(b in raw_t.lower() for b in BANNED_WORDS):
                        continue
                    try:
                        val = float(raw_p)
                    except ValueError:
                        continue
                    if val > 0:
                        offers.append({
                            "store": sname,
                            "raw_title": raw_t,
                            "is_keyshop": is_keyshop(sname),
                            "price": round(val, 2),
                            "url": build_store_url(sname, q),
                        })
                if offers:
                    break
            browser.close()
    except Exception as e:
        log.debug("Playwright fallback skipped: %s", e)
    return offers


def fetch_cffi_aggregators(queries: list[str], expected_number: str | None = None) -> list[dict]:
    offers = []
    for q in queries[:2]:
        try:
            r = cffi_requests.get(
                "https://gg.deals/games/",
                params={"title": q},
                impersonate="chrome124",
                timeout=6,
            )
            if r.status_code == 200:
                links = re.findall(r'href="(/game/[^"]+|/pack/[^"]+|/dlc/[^"]+)"', r.text)
                for rel in dict.fromkeys(links):
                    if expected_number and expected_number not in re.findall(r"\d+", rel.lower()):
                        continue
                    pr = cffi_requests.get("https://gg.deals" + rel, impersonate="chrome124", timeout=6)
                    if pr.status_code == 200:
                        for shop, raw_val in re.findall(r'data-shop-name="([^"]+)"[^>]*data-price-value="([0-9.,]+)"', pr.text, flags=re.I):
                            sname = html.unescape(shop).strip()
                            val = float(raw_val.replace(",", "."))
                            if val > 0 and sname:
                                offers.append({
                                    "store": sname,
                                    "raw_title": q,
                                    "is_keyshop": is_keyshop(sname),
                                    "price": round(val, 2),
                                    "url": build_store_url(sname, q),
                                })
                        if offers:
                            return offers
        except Exception:
            continue
    return offers


def merge_best_by_store(offers: list[dict], ref_retail_pln: float | None = None) -> list[dict]:
    best_by_store: dict[str, dict] = {}
    for o in offers:
        price = float(o.get("price", 0))
        if price <= 0:
            continue
        key = re.sub(r"[^a-z0-9]", "", o["store"].lower())
        if not key:
            continue
        if key not in best_by_store or price < best_by_store[key]["price"]:
            copy_o = dict(o)
            if ref_retail_pln and ref_retail_pln > 0:
                copy_o["retail_price"] = ref_retail_pln
                copy_o["savings"] = max(0, round((1 - price / ref_retail_pln) * 100))
            else:
                copy_o.setdefault("retail_price", price)
                copy_o.setdefault("savings", 0)
            best_by_store[key] = copy_o
    return sorted(best_by_store.values(), key=lambda x: x["price"])

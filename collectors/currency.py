from concurrent.futures import ThreadPoolExecutor
import re
from collectors import aggregator
import fx

CURRENCIES = [
    ("riot-rp", "Riot Points {n} RP (LoL / TFT)", "⚔️", ["League of Legends {n} RP", "Riot Points {n} RP"], "lol league of legends tft riot",
     [(575, 4.99), (1380, 10.99), (2800, 21.99), (4500, 34.99), (6500, 49.99), (13500, 99.99)]),
    ("riot-vp", "Valorant Points {n} VP", "🎯", ["Valorant {n} VP", "Valorant {n} Points"], "valorant val riot",
     [(475, 4.99), (1000, 9.99), (2050, 19.99), (3650, 34.99), (5350, 49.99), (11000, 99.99)]),
    ("vbucks", "V-Bucks {n} (Fortnite)", "🪂", ["Fortnite {n} V-Bucks", "{n} V-Bucks"], "fortnite fn epic",
     [(1000, 8.99), (2800, 22.99), (5000, 36.99), (13500, 89.99)]),
    ("robux", "Robux {n} (Roblox)", "🧱", ["Roblox {n} Robux", "{n} Robux"], "roblox rbx",
     [(400, 4.99), (800, 9.99), (1700, 19.99), (4500, 49.99), (10000, 99.99), (22500, 199.99)]),
    ("genshin", "Genesis Crystals {n} (Genshin Impact)", "✨", ["Genshin Impact {n} Genesis Crystals"], "genshin hoyoverse",
     [(60, 0.99), (300, 4.99), (980, 14.99), (1980, 29.99), (3280, 49.99), (6480, 99.99)]),
    ("hsr", "Oneiric Shards {n} (Honkai: Star Rail)", "🚂", ["Honkai Star Rail {n} Oneiric Shards"], "hsr honkai hoyoverse",
     [(60, 0.99), (300, 4.99), (980, 14.99), (1980, 29.99), (3280, 49.99), (6480, 99.99)]),
    ("zzz", "Monochromes {n} (Zenless Zone Zero)", "📺", ["Zenless Zone Zero {n} Monochromes"], "zzz zenless hoyoverse",
     [(60, 0.99), (300, 4.99), (980, 14.99), (1980, 29.99), (3280, 49.99), (6480, 99.99)]),
    ("apex", "Apex Coins {n}", "🔺", ["Apex Legends {n} Coins", "Apex Coins {n}"], "apex legends ea",
     [(1000, 9.99), (2150, 19.99), (4350, 39.99), (6700, 59.99), (11500, 99.99)]),
    ("cod", "Call of Duty Points {n} CP", "🔫", ["Call of Duty {n} Points", "Call of Duty {n} CP"], "cod warzone bo6",
     [(500, 4.99), (1100, 9.99), (2400, 19.99), (5000, 39.99), (13000, 99.99)]),
    ("overwatch", "Overwatch Coins {n} (Overwatch 2)", "🛡️", ["Overwatch {n} Coins", "Overwatch 2 {n} Coins"], "ow2 overwatch blizzard",
     [(500, 4.99), (1000, 9.99), (2200, 19.99), (5700, 49.99), (11600, 99.99)]),
    ("r6", "R6 Credits {n} (Rainbow Six Siege)", "🚓", ["Rainbow Six {n} Credits", "R6 {n} Credits"], "r6 siege ubisoft",
     [(600, 4.99), (1200, 9.99), (2670, 19.99), (4920, 34.99), (7560, 49.99), (16000, 99.99)]),
    ("fc", "EA Sports FC Points {n}", "⚽", ["EA Sports FC {n} Points", "FC 25 {n} Points"], "fifa fc25 fc26",
     [(500, 4.99), (1050, 9.99), (1600, 14.99), (2800, 24.99), (5900, 49.99), (12000, 99.99)]),
    ("minecoins", "Minecoins {n} (Minecraft)", "⛏️", ["Minecraft {n} Minecoins"], "minecraft mc",
     [(320, 1.99), (1720, 9.99), (3500, 19.99)]),
    ("wow-time", "World of Warcraft Game Time {n} Days", "🐉", ["World of Warcraft {n} Days"], "wow warcraft blizzard",
     [(30, 14.99), (60, 29.99)]),
    ("brawl", "Gems {n} (Brawl Stars)", "⭐", ["Brawl Stars {n} Gems"], "brawl stars supercell",
     [(30, 1.99), (80, 4.99), (170, 9.99), (360, 19.99), (950, 49.99), (2000, 99.99)]),
    ("steam-pln", "Steam Wallet {n} PLN", "💨", ["Steam Gift Card {n} PLN", "Steam {n} PLN"], "steam valve",
     [(20, 5.0), (40, 10.0), (70, 17.5), (100, 25.0), (200, 50.0)]),
    ("steam-usd", "Steam Wallet {n} USD", "💨", ["Steam Gift Card {n} USD", "Steam {n} USD"], "steam valve",
     [(5, 5.0), (10, 10.0), (20, 20.0), (50, 50.0), (100, 100.0)]),
    ("psn-pln", "PlayStation Store {n} PLN", "🎮", ["PlayStation Network {n} PLN", "PSN {n} PLN"], "psn ps4 ps5 sony",
     [(50, 12.5), (100, 25.0), (200, 50.0), (300, 75.0)]),
    ("ps-plus", "PlayStation Plus Essential {n} Months", "➕", ["PlayStation Plus Essential {n} Month", "PlayStation Plus {n} Months"], "ps plus psplus",
     [(1, 9.99), (3, 24.99), (12, 79.99)]),
    ("xbox-pln", "Xbox Gift Card {n} PLN", "🟩", ["Xbox Gift Card {n} PLN", "Xbox {n} PLN"], "xbox microsoft",
     [(50, 12.5), (100, 25.0), (200, 50.0)]),
    ("gamepass", "Xbox Game Pass Ultimate {n} Month(s)", "🚀", ["Xbox Game Pass Ultimate {n} Month"], "gpu game pass",
     [(1, 19.99), (3, 59.99)]),
    ("nintendo", "Nintendo eShop {n} EUR", "🍄", ["Nintendo eShop {n} EUR", "Nintendo {n} EUR"], "nintendo switch",
     [(15, 16.5), (25, 27.5), (50, 55.0)]),
    ("discord", "Discord Nitro {n} Month(s)", "💬", ["Discord Nitro {n} Month"], "discord nitro",
     [(1, 9.99), (12, 99.99)]),
]

PRODUCTS = {}
for slug, fmt, icon, q_tpls, tags, packs in CURRENCIES:
    for n, ref_usd in packs:
        pid = f"cur:{slug}-{n}"
        PRODUCTS[pid] = {
            "id": pid,
            "title": fmt.format(n=n),
            "icon": icon,
            "queries": [tpl.format(n=n) for tpl in q_tpls],
            "amount": n,
            "searchable": f"{fmt.format(n=n)} {tags}".lower(),
            "ref_usd": ref_usd,
        }

BANNED_WORDS = ("account", "konto", "shared", "offline", "random", "dlc", "skin")


def _is_valid_offer(offer_title: str, expected_amount: str) -> bool:
    low = offer_title.lower()
    if any(b in low for b in BANNED_WORDS):
        return False
    numbers = re.findall(r"\b\d+\b", low)
    return expected_amount in numbers


def unit_price_per_100(price_pln: float, units: int) -> float | None:
    if units < 30:
        return None
    return round((price_pln / units) * 100, 2)


def search(q: str) -> list[dict]:
    tokens = q.lower().split()
    out = []
    for p in PRODUCTS.values():
        if all(t in p["searchable"] for t in tokens):
            ref_pln, _, _ = fx.to_pln(p["ref_usd"], "USD")
            out.append({
                "id": p["id"],
                "title": p["title"],
                "thumb": None,
                "icon": p["icon"],
                "cheapest": ref_pln,
                "units": p["amount"],
                "per_100": unit_price_per_100(ref_pln, p["amount"]),
            })
    return out


def fetch_live_offers(pid: str) -> tuple[dict | None, list[dict]]:
    prod = PRODUCTS.get(pid)
    if not prod:
        return None, []

    ref_pln, _, _ = fx.to_pln(prod["ref_usd"], "USD")
    raw_offers = []
    queries = prod["queries"]
    amount = str(prod["amount"])

    with ThreadPoolExecutor(max_workers=3) as ex:
        futures = [
            ex.submit(aggregator.fetch_playwright_offers, queries, amount),
            ex.submit(aggregator.fetch_cffi_aggregators, queries, amount),
            ex.submit(aggregator.fetch_itad_offers, queries[0], amount),
        ]
        for fut in futures:
            try:
                raw_offers.extend(fut.result(timeout=16))
            except Exception:
                pass

    raw_offers.append({
        "store": "Oficjalny sklep (cena katalogowa)",
        "raw_title": prod["title"],
        "is_keyshop": False,
        "price": ref_pln,
        "url": None,
    })

    merged = aggregator.merge_best_by_store(raw_offers, ref_retail_pln=ref_pln)
    game_meta = {
        "id": prod["id"],
        "title": prod["title"],
        "thumb": None,
        "units": prod["amount"],
    }
    return game_meta, merged

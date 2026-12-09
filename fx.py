import time
import requests

_cache = {"rates": {}, "date": None, "ts": 0.0}
TTL = 6 * 3600


def get_rates():
    now = time.time()
    if _cache["rates"] and now - _cache["ts"] < TTL:
        return _cache["rates"], _cache["date"]
    try:
        r = requests.get("https://api.nbp.pl/api/exchangerates/tables/a/?format=json", timeout=6)
        r.raise_for_status()
        table = r.json()[0]
        rates = {"PLN": 1.0}
        for item in table["rates"]:
            rates[item["code"].upper()] = float(item["mid"])
        _cache.update(rates=rates, date=table["effectiveDate"], ts=now)
    except (requests.RequestException, KeyError, IndexError, ValueError):
        _cache["ts"] = now - TTL + 300
    return _cache["rates"], _cache["date"]


def to_pln(amount: float, currency: str) -> tuple[float, float | None, str | None]:
    currency = (currency or "USD").upper()
    if currency == "PLN":
        return round(amount, 2), 1.0, None
    rates, date = get_rates()
    rate = rates.get(currency)
    if not rate:
        fallback = {"USD": 4.00, "EUR": 4.30, "GBP": 5.05}
        rate = fallback.get(currency, 1.0)
        return round(amount * rate, 2), None, None
    return round(amount * rate, 2), rate, date

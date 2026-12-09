import json
import logging
import os
import re
from concurrent.futures import ThreadPoolExecutor
import requests
import aliases
import config

log = logging.getLogger(__name__)
_suggest_cache = {}
_verify_cache = {}

KINDS = {
    "games": "gier komputerowych",
    "currency": "walut w grach i kart podarunkowych (np. Riot Points, V-Bucks, Robux, Steam Wallet)",
}


def _extract_error(r) -> str:
    try:
        body = r.json()
        if isinstance(body, dict):
            err = body.get("error")
            if isinstance(err, dict) and err.get("message"):
                return f"HTTP {r.status_code}: {err['message'][:140]}"
            if isinstance(err, str):
                return f"HTTP {r.status_code}: {err[:140]}"
    except Exception:
        pass
    return f"HTTP {r.status_code}: {r.text[:140]}"


def _check(r):
    if r.status_code >= 400:
        raise RuntimeError(_extract_error(r))


def _gemini(key: str, prompt: str) -> str:
    model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash-lite").strip()
    r = requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        headers={"x-goog-api-key": key},
        json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
        },
        timeout=15,
    )
    _check(r)
    return r.json()["candidates"][0]["content"]["parts"][0]["text"]


def _openai(key: str, prompt: str) -> str:
    model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini").strip()
    r = requests.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {key}"},
        json={
            "model": model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "user", "content": prompt}],
        },
        timeout=15,
    )
    _check(r)
    return r.json()["choices"][0]["message"]["content"]


def _get_providers() -> list[tuple[str, callable, str]]:
    out = []
    if g_key := os.environ.get("GEMINI_API_KEY", "").strip():
        out.append(("Gemini", _gemini, g_key))
    if o_key := os.environ.get("OPENAI_API_KEY", "").strip():
        out.append(("OpenAI", _openai, o_key))
    return out


def _ask_json(name: str, fn: callable, key: str, prompt: str) -> tuple[dict | None, str | None]:
    try:
        raw = fn(key, prompt).strip()
        cleaned = re.sub(r"^```(?:json)?|```$", "", raw, flags=re.M).strip()
        data = json.loads(cleaned)
        if isinstance(data, dict):
            return data, None
        return None, f"{name}: Nieprawidłowy format JSON"
    except Exception as e:
        msg = str(e) or repr(e)
        log.warning("Błąd LLM (%s): %s", name, msg)
        return None, f"{name}: {msg}"


def suggest(q: str, kind: str) -> tuple[list[str], str]:
    cache_key = (q.lower(), kind)
    if cache_key in _suggest_cache:
        return _suggest_cache[cache_key]

    providers = _get_providers()
    candidates: list[str] = []
    used_sources: list[str] = []

    if providers:
        prompt = (
            f"Użytkownik wpisał w wyszukiwarce porównywarki cen {KINDS.get(kind, KINDS['games'])} frazę: \"{q}\". "
            "Wyszukiwarka nie znalazła żadnych wyników (prawdopodobnie literówka, np. 'lague' zamiast 'league', albo skrót). "
            "Podaj od 1 do 3 najbardziej prawdopodobnych, poprawnych nazw tytułów gier lub walut, o które mogło chodzić użytkownikowi. "
            "Jeśli fraza jest skrótem lub częścią nazwy, podaj pełną oficjalną nazwę (np. 'League of Legends', 'Riot Points'). "
            'Odpowiedz WYŁĄCZNIE poprawnym JSON-em: {"suggestions": ["Propozycja 1", "Propozycja 2"]}.'
        )

        with ThreadPoolExecutor(max_workers=2) as ex:
            futures = [(name, ex.submit(_ask_json, name, fn, key, prompt)) for name, fn, key in providers]
            for name, fut in futures:
                res, _ = fut.result()
                if not res:
                    continue
                items = res.get("suggestions")
                if isinstance(items, list):
                    added = False
                    for item in items:
                        if isinstance(item, str) and item.strip():
                            candidates.append(item.strip())
                            added = True
                    if added:
                        used_sources.append(name)
                elif isinstance(res.get("suggestion"), str) and res["suggestion"].strip():
                    candidates.append(res["suggestion"].strip())
                    used_sources.append(name)

    for fuzzy_cand in aliases.fuzzy_suggestions(q, kind):
        candidates.append(fuzzy_cand)
        if not used_sources:
            used_sources.append("Słownik lokalny")

    deduped: list[str] = []
    seen = {q.strip().lower()}
    for c in candidates:
        low = c.lower()
        if low not in seen:
            seen.add(low)
            deduped.append(c)

    source_label = " + ".join(dict.fromkeys(used_sources)) if used_sources else ""
    result = (deduped[:4], source_label)
    if deduped:
        _suggest_cache[cache_key] = result
    return result


def verify_offers(product_title: str, kind: str, offers: list[dict]) -> tuple[list[dict], dict]:
    if not offers:
        return [], {"verified": False, "models": [], "consensus": "Brak ofert do weryfikacji"}

    providers = _get_providers()
    if not providers:
        for o in offers:
            o["verified_by"] = []
        return offers, {"verified": False, "models": [], "consensus": "Tryb lokalny (brak kluczy LLM w .env)"}

    indexed = [
        {
            "idx": i,
            "store": o["store"],
            "raw_title": o.get("raw_title") or product_title,
            "price_pln": o["price"],
            "is_keyshop": o.get("is_keyshop", False),
        }
        for i, o in enumerate(offers)
    ]

    cache_key = (product_title.lower(), kind, json.dumps(indexed, sort_keys=True))
    if cache_key in _verify_cache:
        valid_indices_by_model, meta = _verify_cache[cache_key]
    else:
        prompt = (
            f"Jesteś audytorem danych w porównywarce cen ({KINDS.get(kind, KINDS['games'])}).\n"
            f"Szukany produkt docelowy: \"{product_title}\".\n"
            "Sprawdź poniższą listę ofert ze sklepów i odrzuć te, które są błędne:\n"
            "- konto (account/shared/offline) zamiast klucza/doładowania,\n"
            "- inny nominał / inna ilość waluty niż w produkcie docelowym,\n"
            "- dodatek DLC, skin, soundtrack lub losowy klucz (random key) zamiast właściwego produktu,\n"
            "- oczywisty błąd cenowy (np. 0.01 zł lub 9999 zł).\n\n"
            f"Oferty: {json.dumps(indexed, ensure_ascii=False)}\n\n"
            'Odpowiedz WYŁĄCZNIE poprawnym JSON-em: {"valid_indices": [0, 1], "reason": "krótkie uzasadnienie po polsku"}'
        )

        valid_indices_by_model: dict[str, set[int]] = {}
        reasons = []
        errors = []
        with ThreadPoolExecutor(max_workers=2) as ex:
            futures = [(name, ex.submit(_ask_json, name, fn, key, prompt)) for name, fn, key in providers]
            for name, fut in futures:
                data, err = fut.result()
                if err:
                    errors.append(err)
                elif data and isinstance(data.get("valid_indices"), list):
                    valid_indices_by_model[name] = {
                        int(x) for x in data["valid_indices"] if isinstance(x, (int, float))
                    }
                    if data.get("reason"):
                        reasons.append(f"{name}: {data['reason']}")

        models_used = list(valid_indices_by_model.keys())
        if len(models_used) >= 2:
            consensus = f"Podwójna weryfikacja ({' + '.join(models_used)})"
        elif len(models_used) == 1:
            consensus = f"Pojedyncza weryfikacja ({models_used[0]})"
        else:
            consensus = "Filtry lokalne (API LLM chwilowo przeciążone)"

        notes_parts = reasons[:2] + errors[:1]
        meta = {
            "verified": len(models_used) > 0,
            "models": models_used,
            "consensus": consensus,
            "notes": " | ".join(notes_parts),
        }
        if models_used:
            _verify_cache[cache_key] = (valid_indices_by_model, meta)

    models_used = meta["models"]
    if not models_used:
        for o in offers:
            o["verified_by"] = []
        return offers, meta

    verified_offers = []
    for i, o in enumerate(offers):
        approvers = [m for m in models_used if i in valid_indices_by_model.get(m, set())]
        if approvers:
            copy_o = dict(o)
            copy_o["verified_by"] = approvers
            verified_offers.append(copy_o)

    if not verified_offers:
        for o in offers:
            o["verified_by"] = []
        meta["consensus"] += " (zachowano oferty bazowe)"
        return offers, meta

    return verified_offers, meta

import argparse
import csv
import re
import sys
from dataclasses import dataclass
from pathlib import Path
import requests

BASE_URL = "http://127.0.0.1:5000"
CURRENCY_KEYWORDS = ("riot", "points", "vbucks", "robux", "psn", "steam")


@dataclass(frozen=True)
class SearchHit:
    id: str
    title: str
    cheapest_pln: float


@dataclass(frozen=True)
class OfferRow:
    store: str
    price_pln: float
    savings_pct: int


def detect_kind(query: str) -> str:
    q_lower = query.lower()
    return "currency" if any(kw in q_lower for kw in CURRENCY_KEYWORDS) else "games"


def search_product(session: requests.Session, query: str) -> list[SearchHit]:
    kind = detect_kind(query)
    resp = session.get(
        f"{BASE_URL}/api/search",
        params={"q": query, "kind": kind},
        timeout=10,
    )
    resp.raise_for_status()
    payload = resp.json()

    raw_items = payload if isinstance(payload, list) else payload.get("results", [])

    return [
        SearchHit(
            id=str(item["id"]),
            title=str(item["title"]),
            cheapest_pln=float(item["cheapest"]),
        )
        for item in raw_items
        if all(k in item for k in ("id", "title", "cheapest"))
    ]


def fetch_offers(session: requests.Session, item_id: str) -> list[OfferRow]:
    resp = session.get(f"{BASE_URL}/api/item/{item_id}", timeout=10)
    resp.raise_for_status()
    payload = resp.json()

    raw_offers = payload if isinstance(payload, list) else payload.get("offers", [])

    return [
        OfferRow(
            store=str(offer["store"]),
            price_pln=float(offer["price"]),
            savings_pct=int(offer.get("savings", 0)),
        )
        for offer in raw_offers
        if all(k in offer for k in ("store", "price"))
    ]


def write_csv(file_path: Path, product_title: str, offers: list[OfferRow]) -> None:
    with file_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(["Produkt", "Sklep", "Cena_PLN", "Znizka_Pct"])
        for offer in offers:
            writer.writerow([
                product_title,
                offer.store,
                f"{offer.price_pln:.2f}",
                f"{offer.savings_pct}%",
            ])


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Narzędzie CLI eksportujące najtańsze oferty z lokalnego API GameDealsy do pliku CSV."
    )
    parser.add_argument(
        "query",
        nargs="*",
        default=["Elden", "Ring"],
        help="Nazwa gry lub waluty (domyślnie: Elden Ring)",
    )
    parser.add_argument(
        "-o", "--output-dir",
        type=Path,
        default=Path("."),
        help="Katalog docelowy dla pliku CSV",
    )
    args = parser.parse_args()
    query = " ".join(args.query)

    print("=== Eksporter Raportu Cenowego (CLI) ===")
    print(f"Szukam w API: {query}")

    try:
        with requests.Session() as session:
            hits = search_product(session, query)
            if not hits:
                print(f"Brak wyników dla zapytania: {query}")
                return 0

            best = hits[0]
            print(f"Wybrano produkt: {best.title} (ID: {best.id}, od {best.cheapest_pln:.2f} PLN)")

            offers = fetch_offers(session, best.id)

            safe_title = re.sub(r"[^a-zA-Z0-9]+", "_", best.title).strip("_")
            output_file = args.output_dir / f"raport_{safe_title}.csv"
            write_csv(output_file, best.title, offers)

            print(f"Zapisano ofert: {len(offers)} -> {output_file}")
            return 0

    except requests.ConnectionError:
        print(
            f"Nie udało się połączyć z serwerem Flask ({BASE_URL}). Upewnij się, że app.py działa.",
            file=sys.stderr,
        )
        return 1
    except requests.HTTPError as exc:
        print(f"Błąd HTTP z API: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
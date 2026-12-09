import csv
from pathlib import Path
from unittest.mock import MagicMock
import pytest

from export_cli import OfferRow, SearchHit, detect_kind, fetch_offers, search_product, write_csv


@pytest.mark.parametrize(
    ("query", "expected_kind"),
    [
        ("Elden Ring", "games"),
        ("Cyberpunk 2077", "games"),
        ("1000 Riot Points", "currency"),
        ("Fortnite VBucks", "currency"),
        ("Steam Gift Card 50 PLN", "currency"),
        ("PSN 100", "currency"),
    ],
)
def test_detect_kind(query: str, expected_kind: str) -> None:
    assert detect_kind(query) == expected_kind


def test_write_csv_creates_valid_file_and_escapes_semicolons(tmp_path: Path) -> None:
    output_file = tmp_path / "raport_test.csv"
    offers = [
        OfferRow(store="Steam", price_pln=149.99, savings_pct=50),
        OfferRow(store="GOG; DRM-Free", price_pln=139.00, savings_pct=55),
    ]

    write_csv(output_file, "Wiedźmin 3: Dziki Gon", offers)

    assert output_file.exists()

    with output_file.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f, delimiter=";"))

    assert rows == [
        ["Produkt", "Sklep", "Cena_PLN", "Znizka_Pct"],
        ["Wiedźmin 3: Dziki Gon", "Steam", "149.99", "50%"],
        ["Wiedźmin 3: Dziki Gon", "GOG; DRM-Free", "139.00", "55%"],
    ]


def test_search_product_parses_api_response() -> None:
    mock_session = MagicMock()
    mock_response = MagicMock()
    mock_response.json.return_value = {
        "results": [
            {"id": "123", "title": "Elden Ring", "cheapest": 179.90},
            {"id": "456", "title": "Elden Ring Deluxe", "cheapest": 249.00},
        ]
    }
    mock_session.get.return_value = mock_response

    hits = search_product(mock_session, "Elden Ring")

    assert hits == [
        SearchHit(id="123", title="Elden Ring", cheapest_pln=179.90),
        SearchHit(id="456", title="Elden Ring Deluxe", cheapest_pln=249.00),
    ]
    mock_session.get.assert_called_once_with(
        "http://127.0.0.1:5000/api/search",
        params={"q": "Elden Ring", "kind": "games"},
        timeout=10,
    )


def test_fetch_offers_handles_empty_offers() -> None:
    mock_session = MagicMock()
    mock_response = MagicMock()
    mock_response.json.return_value = {"offers": []}
    mock_session.get.return_value = mock_response

    offers = fetch_offers(mock_session, "123")

    assert offers == []
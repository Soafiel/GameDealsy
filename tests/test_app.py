from unittest.mock import patch
import app as flask_app
import aliases
import llm
from collectors import aggregator, currency


def test_currency_search_and_unit_calculator():
    hits = currency.search("lol rp")
    assert len(hits) >= 5
    p1380 = next(h for h in hits if h["id"] == "cur:riot-rp-1380")
    assert p1380["units"] == 1380
    assert p1380["per_100"] is not None and p1380["per_100"] > 0


def test_currency_offer_filter_rejects_accounts():
    assert currency._is_valid_offer("Riot Points 1380 RP Key EU", "1380") is True
    assert currency._is_valid_offer("LoL Account with 1380 RP", "1380") is False


def test_aggregator_merge_best_by_store():
    offers = [
        {"store": "Eneba", "price": 42.5, "is_keyshop": True},
        {"store": "Eneba", "price": 39.9, "is_keyshop": True},
        {"store": "Kinguin", "price": 41.0, "is_keyshop": True},
    ]
    merged = aggregator.merge_best_by_store(offers, ref_retail_pln=45.0)
    assert len(merged) == 2
    assert merged[0]["store"] == "Eneba"
    assert merged[0]["price"] == 39.9


def test_watchlist_crud_and_trigger():
    client = flask_app.app.test_client()
    client.delete("/api/watchlist")
    res = client.post("/api/watchlist", json={
        "game_id": "cur:riot-rp-1380",
        "title": "Riot Points 1380 RP",
        "kind": "currency",
        "target_price": 50.0,
        "last_price": 45.0,
    })
    assert res.status_code == 200
    items = res.get_json()
    assert len(items) == 1
    assert items[0]["triggered"] is True
    client.delete("/api/watchlist?game_id=cur:riot-rp-1380")


def test_export_csv_and_json():
    client = flask_app.app.test_client()
    csv_res = client.get("/api/export/cur:riot-rp-1380?format=csv")
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.content_type
    json_res = client.get("/api/export/cur:riot-rp-1380?format=json")
    assert json_res.status_code == 200
    assert "offers" in json_res.get_json()


def test_fuzzy_typo_correction():
    suggestions = aliases.fuzzy_suggestions("lague")
    assert any("league" in s.lower() for s in suggestions)


def test_llm_multi_suggestions():
    fake_providers = [
        ("Gemini", lambda k, p: '{"suggestions": ["League of Legends", "Rocket League"]}', "fake-g"),
    ]
    with patch.object(llm, "_get_providers", return_value=fake_providers):
        suggestions, src = llm.suggest("lague", "games")
        assert "League of Legends" in suggestions
        assert "Gemini" in src

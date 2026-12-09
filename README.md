# Gdzie Najtaniej? — Porównywarka cen gier i walut w grach (v7)

Kompletna porównywarka cen gier oraz walut / kart podarunkowych z funkcjami:
- **Gorące okazje dnia** na stronie głównej (CheapShark + NBP PLN)
- **Wykres historii zmian cen** oraz wyliczanie **Historical Low** (SVG + SQLite `prices`)
- **Lista obserwowanych i alerty cenowe** (`♡ Obserwuj` + próg docelowej kwoty w PLN w bazie SQLite)
- **Kalkulator opłacalności walut** (`zł / 100 jednostek waluty` dla Riot Points, V-Bucks, Robux itp.)
- **Filtry sklepów (Wszystkie / Oficjalne / Keyshopy), sortowanie i symulator kodu rabatowego (`-X%`)**
- **Eksport raportów ofert do CSV oraz JSON** (`/api/export/<id>?format=csv|json`)
- **Narzędzie CLI w Javie (`java/PriceReportExporter.java`)** pobierające oferty z API lub generujące raport CSV

## Szybki start (Python)
```bash
py -m venv .venv
.venv\Scripts\activate
py -m pip install -r requirements.txt
copy .env.example .env
py app.py
```

## Narzędzie CLI w Javie
```bash
javac java/PriceReportExporter.java
java -cp java PriceReportExporter "Elden Ring"
```

## Testy
```bash
py -m pytest
```

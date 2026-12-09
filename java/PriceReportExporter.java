import java.io.FileWriter;
import java.io.IOException;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Narzędzie CLI w Javie współpracujące z lokalnym API porównywarki cen (http://127.0.0.1:5000).
 * Wyszukuje grę/walutę, pobiera zestawienie ofert z najtańszego dopasowania i eksportuje raport CSV.
 *
 * Kompilacja: javac java/PriceReportExporter.java
 * Uruchomienie: java -cp java PriceReportExporter "Elden Ring"
 */
public class PriceReportExporter {

    private static final String BASE_URL = "http://127.0.0.1:5000";

    private record SearchHit(String id, String title, double cheapestPln) {}
    private record OfferRow(String store, double pricePln, int savingsPct) {}

    public static void main(String[] args) {
        String query = args.length > 0 ? String.join(" ", args) : "Elden Ring";
        HttpClient client = HttpClient.newBuilder()
                .connectTimeout(Duration.ofSeconds(10))
                .build();

        try {
            System.out.println("=== Eksporter Raportu Cenowego (Java CLI) ===");
            System.out.println("Szukam w API: " + query);

            String encoded = URLEncoder.encode(query, StandardCharsets.UTF_8);
            String kind = query.toLowerCase().matches(".*(riot|points|vbucks|robux|psn|steam).*") ? "currency" : "games";
            HttpRequest searchReq = HttpRequest.newBuilder()
                    .uri(URI.create(BASE_URL + "/api/search?q=" + encoded + "&kind=" + kind))
                    .GET()
                    .build();

            HttpResponse<String> searchRes = client.send(searchReq, HttpResponse.BodyHandlers.ofString());
            if (searchRes.statusCode() != 200) {
                System.err.println("Błąd API wyszukiwania: HTTP " + searchRes.statusCode());
                return;
            }

            List<SearchHit> hits = parseHits(searchRes.body());
            if (hits.isEmpty()) {
                System.out.println("Brak wyników dla zapytania: " + query);
                return;
            }

            SearchHit best = hits.get(0);
            System.out.printf("Wybrano produkt: %s (ID: %s, od %.2f PLN)%n", best.title(), best.id(), best.cheapestPln());

            HttpRequest itemReq = HttpRequest.newBuilder()
                    .uri(URI.create(BASE_URL + "/api/item/" + URLEncoder.encode(best.id(), StandardCharsets.UTF_8)))
                    .GET()
                    .build();

            HttpResponse<String> itemRes = client.send(itemReq, HttpResponse.BodyHandlers.ofString());
            List<OfferRow> offers = parseOffers(itemRes.body());

            String fileName = "raport_" + best.title().replaceAll("[^a-zA-Z0-9]+", "_") + ".csv";
            writeCsv(fileName, best.title(), offers);
            System.out.println("Zapisano ofert: " + offers.size() + " -> " + fileName);

        } catch (IOException | InterruptedException e) {
            System.err.println("Nie udało się połączyć z serwerem Flask (" + BASE_URL + "). Upewnij się, że app.py działa.");
            System.err.println("Szczegóły: " + e.getMessage());
        }
    }

    private static List<SearchHit> parseHits(String json) {
        List<SearchHit> out = new ArrayList<>();
        Pattern p = Pattern.compile("\{\s*"cheapest"\s*:\s*([0-9.]+).*?"id"\s*:\s*"([^"]+)".*?"title"\s*:\s*"([^"]+)"", Pattern.DOTALL);
        Matcher m = p.matcher(json);
        while (m.find()) {
            out.add(new SearchHit(m.group(2), m.group(3), Double.parseDouble(m.group(1))));
        }
        return out;
    }

    private static List<OfferRow> parseOffers(String json) {
        List<OfferRow> out = new ArrayList<>();
        Pattern p = Pattern.compile(""price"\s*:\s*([0-9.]+).*?"savings"\s*:\s*([0-9]+).*?"store"\s*:\s*"([^"]+)"", Pattern.DOTALL);
        Matcher m = p.matcher(json);
        while (m.find()) {
            out.add(new OfferRow(m.group(3), Double.parseDouble(m.group(1)), Integer.parseInt(m.group(2))));
        }
        return out;
    }

    private static void writeCsv(String fileName, String productTitle, List<OfferRow> offers) throws IOException {
        try (FileWriter fw = new FileWriter(fileName, StandardCharsets.UTF_8)) {
            fw.write("Produkt;Sklep;Cena_PLN;Znizka_Pct\n");
            for (OfferRow o : offers) {
                fw.write(String.format("%s;%s;%.2f;%d%%\n", productTitle, o.store(), o.pricePln(), o.savingsPct()));
            }
        }
    }
}

type Kind = "games" | "currency";
interface Hit { id: string; title: string; thumb: string | null; icon?: string; cheapest: number; units?: number; per_100?: number | null; }
interface HotDeal { id: string; title: string; thumb: string | null; store: string; price: number; retail_price: number; savings: number; }
interface PriceRow { store: string; is_keyshop: boolean; price: number; retail_price: number; savings: number; url: string | null; verified_by?: string[]; per_100?: number | null; }
interface HistoryPoint { ts: string; price: number; store: string; }
interface WatchItem { game_id: string; title: string; kind: Kind; target_price: number; last_price: number | null; triggered?: boolean; }
interface VerificationMeta { verified: boolean; models: string[]; consensus: string; notes?: string; }
interface Detail {
  game: { id: string; title: string } | null;
  kind: Kind;
  units: number | null;
  prices: PriceRow[];
  history: HistoryPoint[];
  historical_low: number | null;
  watched: WatchItem | null;
  currency: string;
  fx_date: string | null;
  verification?: VerificationMeta;
}
interface SearchResp { hits: Hit[]; currency: string; searched_as: string | null; suggestion: string | null; suggestions?: string[]; suggestion_source?: string; }
interface HistoryItem { query: string; kind: Kind; }

const $ = <T extends HTMLElement>(id: string): T => document.getElementById(id) as T;
const q = $<HTMLInputElement>("q");
const results = $<HTMLUListElement>("results");
const detail = $("detail");
const statusEl = $("status");
const historyEl = $("history");
const hotDealsEl = $("hotDealsSection");
const watchlistPanel = $("watchlistPanel");
const watchToggle = $("watchToggle");
const watchCount = $("watchCount");
const tabs = Array.from(document.querySelectorAll<HTMLButtonElement>(".tab"));

const PLACEHOLDERS: Record<Kind, string> = {
  games: "Szukaj gry, np. Elden Ring, Cyberpunk 2077",
  currency: "Szukaj waluty, np. Riot Points, V-Bucks, Robux, PSN",
};

let kind: Kind = "games";
let lastResultsHtml = "";
let searchAbort: AbortController | null = null;
let currentDetail: Detail | null = null;
let storeFilter: "all" | "official" | "keyshop" = "all";
let sortMode: "price" | "savings" = "price";
let couponPct = 0;

const esc = (s: string): string =>
  s.replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]!));
const money = (n: number): string => `${n.toFixed(2).replace(".", ",")} zł`;

async function getJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    const b = await res.json().catch(() => ({}));
    throw new Error(`${b.error ?? "Błąd serwera"}`);
  }
  return res.json() as Promise<T>;
}

function setKind(k: Kind): void {
  kind = k;
  tabs.forEach(t => t.classList.toggle("active", t.dataset.kind === k));
  q.placeholder = PLACEHOLDERS[k];
  results.innerHTML = "";
  detail.hidden = true;
  statusEl.textContent = "";
  if (q.value.trim().length >= 2) {
    hotDealsEl.hidden = true;
    void search();
  } else {
    hotDealsEl.hidden = k !== "games";
  }
}
tabs.forEach(t => t.addEventListener("click", () => setKind(t.dataset.kind as Kind)));

let timer: number | undefined;
q.addEventListener("input", () => { window.clearTimeout(timer); timer = window.setTimeout(() => void search(), 350); });

async function loadHotDeals(): Promise<void> {
  try {
    const data = await getJson<{ deals: HotDeal[] }>("/api/hot-deals");
    if (!data.deals.length) return;
    hotDealsEl.innerHTML = `
      <div class="section-title">🔥 Gorące okazje dnia</div>
      <div class="hot-grid">
        ${data.deals.map(d => `
          <div class="hot-card" data-id="${esc(d.id)}">
            ${d.thumb ? `<img src="${esc(d.thumb)}" alt="">` : ""}
            <div class="hot-body">
              <strong>${esc(d.title)}</strong>
              <small style="color:var(--muted)">${esc(d.store)}</small>
              <div class="hot-meta">
                <span class="from">${money(d.price)}</span>
                ${d.savings > 0 ? `<span class="hot-cut">-${d.savings}%</span>` : ""}
              </div>
            </div>
          </div>
        `).join("")}
      </div>`;
  } catch {
    hotDealsEl.innerHTML = "";
  }
}

hotDealsEl.addEventListener("click", ev => {
  const card = (ev.target as HTMLElement).closest<HTMLElement>(".hot-card");
  if (card?.dataset.id) void showItem(card.dataset.id, false);
});

async function refreshWatchlistBadge(): Promise<WatchItem[]> {
  try {
    const items = await getJson<WatchItem[]>("/api/watchlist");
    const triggeredCount = items.filter(i => i.triggered).length;
    watchCount.textContent = triggeredCount > 0 ? `${items.length} · 🔔${triggeredCount}` : `${items.length}`;
    return items;
  } catch {
    return [];
  }
}

watchToggle.addEventListener("click", async () => {
  if (!watchlistPanel.hidden) {
    watchlistPanel.hidden = true;
    return;
  }
  const items = await refreshWatchlistBadge();
  watchlistPanel.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:.6rem">
      <h3 style="margin:0">♡ Obserwowane gry i alerty cenowe</h3>
      <button id="closeWatch" class="back">Zamknij ✕</button>
    </div>
    ${items.length ? `<div class="wide"><table>
      <tr><th>Produkt</th><th>Aktualna cena</th><th>Cel alertu</th><th>Status</th><th></th></tr>
      ${items.map(it => `
        <tr>
          <td><a href="#" class="watch-open" data-id="${esc(it.game_id)}" style="color:var(--accent);font-weight:600;text-decoration:none">${esc(it.title)}</a></td>
          <td>${it.last_price != null ? money(it.last_price) : "—"}</td>
          <td>${money(it.target_price)}</td>
          <td>${it.triggered ? '<span class="badge">🔔 Cel osiągnięty!</span>' : '<span style="color:var(--muted)">Czeka na spadek</span>'}</td>
          <td><button class="f-btn watch-del" data-id="${esc(it.game_id)}">Usuń</button></td>
        </tr>`).join("")}
    </table></div>` : "<p class='note'>Nie obserwujesz jeszcze żadnego produktu. Wejdź w dowolną grę lub walutę, aby ustawić alert cenowy.</p>"}
  `;
  watchlistPanel.hidden = false;
});

watchlistPanel.addEventListener("click", async ev => {
  const el = ev.target as HTMLElement;
  if (el.id === "closeWatch") { watchlistPanel.hidden = true; return; }
  const openLink = el.closest<HTMLElement>(".watch-open");
  if (openLink?.dataset.id) {
    ev.preventDefault();
    watchlistPanel.hidden = true;
    void showItem(openLink.dataset.id, false);
    return;
  }
  const delBtn = el.closest<HTMLElement>(".watch-del");
  if (delBtn?.dataset.id) {
    await getJson(`/api/watchlist?game_id=${encodeURIComponent(delBtn.dataset.id)}`, { method: "DELETE" });
    await refreshWatchlistBadge();
    watchToggle.click();
    watchToggle.click();
  }
});

async function loadHistory(): Promise<void> {
  try {
    const items = await getJson<HistoryItem[]>("/api/history");
    historyEl.innerHTML = items.length
      ? `<small>Ostatnio:</small>${items.map(i =>
          `<button class="chip" data-q="${esc(i.query)}" data-kind="${i.kind}">${i.kind === "currency" ? "💎" : "🎮"} ${esc(i.query)}</button>`).join("")}
         <button class="chip clear" data-clear="1">wyczyść</button>`
      : "";
  } catch { historyEl.innerHTML = ""; }
}

historyEl.addEventListener("click", async ev => {
  const b = (ev.target as HTMLElement).closest("button");
  if (!b) return;
  if (b.dataset.clear) { await getJson("/api/history", { method: "DELETE" }); void loadHistory(); return; }
  q.value = b.dataset.q ?? "";
  setKind((b.dataset.kind as Kind) ?? "games");
});

async function search(): Promise<void> {
  const term = q.value.trim();
  detail.hidden = true;
  if (term.length < 2) {
    results.innerHTML = "";
    statusEl.textContent = "";
    hotDealsEl.hidden = kind !== "games";
    return;
  }

  hotDealsEl.hidden = true;
  searchAbort?.abort();
  searchAbort = new AbortController();

  statusEl.textContent = "Szukam…";
  try {
    const r = await getJson<SearchResp>(`/api/search?q=${encodeURIComponent(term)}&kind=${kind}`, {
      signal: searchAbort.signal,
    });
    if (!r.hits.length) {
      results.innerHTML = lastResultsHtml = "";
      const list = r.suggestions && r.suggestions.length ? r.suggestions : (r.suggestion ? [r.suggestion] : []);
      if (list.length) {
        const srcBadge = r.suggestion_source ? `<span class="suggest-source">🤖 Weryfikacja: ${esc(r.suggestion_source)}</span>` : "";
        const buttons = list.map(s => `<button class="suggest" data-suggest="${esc(s)}">${esc(s)}</button>`).join("");
        statusEl.innerHTML = `
          <div class="suggest-box">
            <div class="suggest-head"><span>Brak dokładnych wyników dla <b>„${esc(term)}”</b>.</span>${srcBadge}</div>
            <div>Czy chodziło Ci o:</div>
            <div class="suggest-list">${buttons}</div>
          </div>`;
      } else {
        statusEl.innerHTML = `Brak wyników dla „${esc(term)}”.`;
      }
      return;
    }
    statusEl.textContent = r.searched_as ? `Szukano: ${r.searched_as}` : "";
    results.innerHTML = lastResultsHtml = r.hits.map(h => `
      <li data-id="${esc(h.id)}">
        ${h.thumb ? `<img src="${esc(h.thumb)}" alt="">` : `<div class="icon">${h.icon ?? "🎮"}</div>`}
        <div class="title-col">
          <strong>${esc(h.title)}</strong>
          ${h.per_100 ? `<span class="unit-pill">Przelicznik: ${money(h.per_100)} / 100 jedn.</span>` : ""}
        </div>
        <span class="from">od ${money(h.cheapest)}</span>
      </li>`).join("");
    void loadHistory();
  } catch (e) {
    if ((e as Error).name === "AbortError") return;
    statusEl.textContent = (e as Error).message;
  }
}

statusEl.addEventListener("click", ev => {
  const btn = (ev.target as HTMLElement).closest<HTMLElement>("[data-suggest]");
  if (btn?.dataset.suggest) { q.value = btn.dataset.suggest; void search(); }
});

results.addEventListener("click", ev => {
  const li = (ev.target as HTMLElement).closest("li");
  if (li?.dataset.id) void showItem(li.dataset.id, false);
});

function buildHistorySvg(points: HistoryPoint[]): string {
  if (points.length < 2) {
    return `<div class="note">Za mało punktów pomiarowych do narysowania wykresu (odśwież produkt w innym czasie, aby zebrać historię).</div>`;
  }
  const w = 780, h = 100, pad = 14;
  const vals = points.map(p => p.price);
  const minV = Math.min(...vals);
  const maxV = Math.max(...vals);
  const span = Math.max(0.5, maxV - minV);

  const coords = points.map((pt, idx) => {
    const x = pad + (idx / (points.length - 1)) * (w - pad * 2);
    const y = h - pad - ((pt.price - minV) / span) * (h - pad * 2);
    return { x, y, pt };
  });
  const poly = coords.map(c => `${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(" ");
  const dots = coords.map(c =>
    `<circle cx="${c.x.toFixed(1)}" cy="${c.y.toFixed(1)}" r="4" fill="var(--accent)"><title>${esc(c.pt.ts)}: ${money(c.pt.price)} (${esc(c.pt.store)})</title></circle>`
  ).join("");

  return `
    <div class="chart-box">
      <div style="display:flex;justify-content:space-between;font-size:.82rem;color:var(--muted);margin-bottom:.3rem">
        <span>📈 Historia najniższej ceny (${points.length} pomiarów)</span>
        <span>Min: <b>${money(minV)}</b> · Max: <b>${money(maxV)}</b></span>
      </div>
      <svg viewBox="0 0 ${w} ${h}" preserveAspectRatio="none">
        <polyline fill="none" stroke="var(--accent)" stroke-width="2.5" points="${poly}" />
        ${dots}
      </svg>
    </div>`;
}

function renderDetailPanel(): void {
  const d = currentDetail;
  if (!d) return;
  const id = d.game?.id ?? "";
  const title = d.game?.title ?? "";

  let filtered = d.prices.filter(row => {
    if (storeFilter === "official") return !row.is_keyshop;
    if (storeFilter === "keyshop") return row.is_keyshop;
    return true;
  }).map(row => {
    const effPrice = couponPct > 0 ? Math.max(0.01, row.price * (1 - couponPct / 100)) : row.price;
    const effPer100 = d.units && d.units >= 30 ? Math.round((effPrice / d.units) * 10000) / 100 : null;
    return { ...row, effPrice, effPer100 };
  });

  if (sortMode === "savings") {
    filtered.sort((a, b) => b.savings - a.savings || a.effPrice - b.effPrice);
  } else {
    filtered.sort((a, b) => a.effPrice - b.effPrice);
  }

  const last = filtered.length - 1;
  const rows = filtered.map((r, i) => {
    const vb = r.verified_by ?? [];
    const aiBadge = vb.length >= 2
      ? `<span class="badge" style="background:var(--accent)">✓ 2/2 AI</span>`
      : vb.length === 1
      ? `<span class="badge" style="background:var(--accent);opacity:.8">✓ 1 AI</span>`
      : "";
    return `
      <tr class="${i === 0 ? "cheapest" : i === last && last > 0 ? "priciest" : ""}">
        <td>
          ${esc(r.store)}
          ${i === 0 ? '<span class="badge">najtaniej</span>' : ""}
          ${r.is_keyshop ? '<span class="badge" style="opacity:.75">keyshop</span>' : ""}
          ${aiBadge}
        </td>
        <td>${money(r.effPrice)}${couponPct > 0 ? ` <small style="color:var(--muted)">(bez kodu ${money(r.price)})</small>` : ""}</td>
        ${d.units ? `<td>${r.effPer100 != null ? `${money(r.effPer100)} / 100` : "—"}</td>` : ""}
        <td>${r.savings > 0 ? `-${Math.round(r.savings)}%` : "—"}</td>
        <td>${r.url ? `<a class="buy" href="${esc(r.url)}" target="_blank" rel="noopener">Przejdź</a>` : ""}</td>
      </tr>`;
  }).join("");

  const stat = (cls: string, label: string, v: string): string =>
    `<div class="stat ${cls}"><small>${label}</small><b>${v}</b></div>`;

  const defaultTarget = d.watched ? d.watched.target_price : (filtered[0] ? Math.max(1, Math.floor(filtered[0].effPrice * 0.9)) : 50);

  detail.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;gap:.5rem;flex-wrap:wrap;margin-bottom:8px">
      <button id="back" class="back">← Wróć do wyników</button>
      <div style="display:flex;gap:.4rem;flex-wrap:wrap">
        <a class="refresh-btn" href="/api/export/${encodeURIComponent(id)}?format=csv">⬇ Eksport CSV</a>
        <a class="refresh-btn" href="/api/export/${encodeURIComponent(id)}?format=json" target="_blank">⬇ JSON</a>
        <button id="refresh" class="refresh-btn" data-id="${esc(id)}">↻ Odśwież na żywo</button>
      </div>
    </div>
    <div class="panel">
      <h2>${esc(title)}</h2>
      <div class="watch-bar">
        <span>🔔 Alert cenowy (PLN):</span>
        <input id="targetPriceInput" type="number" step="1" min="1" value="${defaultTarget}">
        <button id="saveWatchBtn" class="f-btn active" type="button">${d.watched ? "Aktualizuj alert" : "♡ Obserwuj"}</button>
        ${d.watched ? `<button id="removeWatchBtn" class="f-btn" type="button">Usuń alert</button>` : ""}
      </div>

      ${filtered.length ? `<div class="stats">
        ${stat("good", "Najtaniej teraz", `${money(filtered[0].effPrice)} · ${esc(filtered[0].store)}`)}
        ${d.historical_low != null ? stat("", "Historyczne minimum", money(d.historical_low)) : ""}
        ${stat("bad", "Najdrożej", `${money(filtered[last].effPrice)} · ${esc(filtered[last].store)}`)}
        ${stat("", "Oszczędzasz", money(filtered[last].effPrice - filtered[0].effPrice))}
      </div>` : "<p>Brak ofert spełniających wybrane filtry.</p>"}

      <div class="toolbar">
        <div class="filter-group">
          <button class="f-btn ${storeFilter === "all" ? "active" : ""}" data-filter="all">Wszystkie (${d.prices.length})</button>
          <button class="f-btn ${storeFilter === "official" ? "active" : ""}" data-filter="official">Oficjalne</button>
          <button class="f-btn ${storeFilter === "keyshop" ? "active" : ""}" data-filter="keyshop">Keyshopy</button>
        </div>
        <div class="filter-group">
          <button class="f-btn ${sortMode === "price" ? "active" : ""}" data-sort="price">Cena ↑</button>
          <button class="f-btn ${sortMode === "savings" ? "active" : ""}" data-sort="savings">Zniżka % ↓</button>
        </div>
        <div class="coupon-box">
          <label for="couponInput">Kod -%:</label>
          <input id="couponInput" type="number" min="0" max="80" value="${couponPct || ""}" placeholder="np. 10">
        </div>
      </div>

      <div class="wide">
        <table>
          <tr>
            <th>Sklep</th>
            <th>Cena (PLN)</th>
            ${d.units ? "<th>Za 100 jedn.</th>" : ""}
            <th>Zniżka</th>
            <th></th>
          </tr>
          ${rows}
        </table>
      </div>
      ${buildHistorySvg(d.history)}
      <p class="note">${d.fx_date ? `Ceny przeliczone na PLN wg średniego kursu NBP z dnia ${esc(d.fx_date)}.` : "Ceny w PLN."}</p>
    </div>`;
  detail.hidden = false;
}

detail.addEventListener("click", async ev => {
  const target = ev.target as HTMLElement;
  if (target.id === "back") {
    detail.hidden = true;
    results.innerHTML = lastResultsHtml;
    if (!lastResultsHtml && kind === "games") hotDealsEl.hidden = false;
    return;
  }
  if (target.id === "refresh" && target.dataset.id) {
    void showItem(target.dataset.id, true);
    return;
  }
  const fBtn = target.closest<HTMLElement>("[data-filter]");
  if (fBtn?.dataset.filter) {
    storeFilter = fBtn.dataset.filter as "all" | "official" | "keyshop";
    renderDetailPanel();
    return;
  }
  const sBtn = target.closest<HTMLElement>("[data-sort]");
  if (sBtn?.dataset.sort) {
    sortMode = sBtn.dataset.sort as "price" | "savings";
    renderDetailPanel();
    return;
  }
  if (target.id === "saveWatchBtn" && currentDetail?.game) {
    const inp = document.getElementById("targetPriceInput") as HTMLInputElement | null;
    const val = Number(inp?.value ?? 0);
    if (val > 0) {
      await getJson("/api/watchlist", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          game_id: currentDetail.game.id,
          title: currentDetail.game.title,
          kind: currentDetail.kind,
          target_price: val,
          last_price: currentDetail.prices[0]?.price ?? null,
        }),
      });
      currentDetail.watched = {
        game_id: currentDetail.game.id,
        title: currentDetail.game.title,
        kind: currentDetail.kind,
        target_price: val,
        last_price: currentDetail.prices[0]?.price ?? null,
      };
      await refreshWatchlistBadge();
      renderDetailPanel();
    }
  }
  if (target.id === "removeWatchBtn" && currentDetail?.game) {
    await getJson(`/api/watchlist?game_id=${encodeURIComponent(currentDetail.game.id)}`, { method: "DELETE" });
    currentDetail.watched = null;
    await refreshWatchlistBadge();
    renderDetailPanel();
  }
});

detail.addEventListener("input", ev => {
  const target = ev.target as HTMLInputElement;
  if (target.id === "couponInput") {
    couponPct = Math.max(0, Math.min(80, Number(target.value) || 0));
    renderDetailPanel();
    const restored = document.getElementById("couponInput") as HTMLInputElement | null;
    if (restored) {
      restored.focus();
      restored.setSelectionRange(restored.value.length, restored.value.length);
    }
  }
});

async function showItem(id: string, forceRefresh: boolean): Promise<void> {
  hotDealsEl.hidden = true;
  statusEl.textContent = forceRefresh ? "Pobieram najnowsze ceny…" : "Ładuję zestawienie ofert…";
  try {
    const url = `/api/item/${encodeURIComponent(id)}${forceRefresh ? "?refresh=1" : ""}`;
    currentDetail = await getJson<Detail>(url);
    storeFilter = "all";
    sortMode = "price";
    couponPct = 0;
    statusEl.textContent = "";
    results.innerHTML = "";
    renderDetailPanel();
  } catch (e) { statusEl.textContent = (e as Error).message; }
}

setKind("games");
void loadHistory();
void loadHotDeals();
void refreshWatchlistBadge();

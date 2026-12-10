import asyncio
from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse, JSONResponse


def create_app(engine) -> FastAPI:
    app = FastAPI(title="Sporttip Profi-Kritiker Web-App")

    @app.get("/", response_class=HTMLResponse)
    async def index():
        return HTMLResponse(content=HTML_PAGE)

    @app.get("/api/matches")
    async def api_matches(
        days: str = Query("0"),
        league: str = Query(""),
        q: str = Query(""),
    ):
        days_map = {
            "0": [0],
            "1": [1],
            "3": [0, 1, 2],
        }
        offsets = days_map.get(days, [0])
        games = await asyncio.to_thread(engine.get_upcoming_matches_for_days, offsets)

        available_leagues = sorted({g["league"] for g in games if g.get("league")})
        search_term = engine.normalize_filter_term(q) if q else ""

        filtered = []
        for g in games:
            if league and g["league"] != league:
                continue
            if search_term:
                blob = f"{g['league']} {g['raw_home']} {g['home_team']} {g['raw_away']} {g['away_team']}".lower()
                if search_term not in blob:
                    continue

            filtered.append({
                "match": f"{g['home_team']} vs. {g['away_team']}",
                "home_team": g["home_team"],
                "away_team": g["away_team"],
                "raw_home": g["raw_home"],
                "league": g["league"],
                "kickoff": engine.format_swiss_time(g["timestamp"], include_date=True) + " Uhr",
                "home_record": g.get("home_record", ""),
                "away_record": g.get("away_record", ""),
                "home_form": g.get("home_form", ""),
                "away_form": g.get("away_form", ""),
            })

        return {"matches": filtered, "leagues": available_leagues}

    @app.get("/api/analyse")
    async def api_analyse(team: str = Query(...)):
        data, error = await asyncio.to_thread(engine.fetch_match_data, team)
        if error:
            return JSONResponse(status_code=404, content={"error": error})

        analysis_text, bets_text, goal_players_text, assist_players_text = await asyncio.to_thread(
            engine.generate_ai_analysis, data
        )

        return {
            "data": data,
            "analysis": analysis_text,
            "bets": bets_text,
            "goal_players": goal_players_text,
            "assist_players": assist_players_text,
        }

    @app.get("/api/kombi")
    async def api_kombi(
        count: int = Query(4, ge=2, le=15),
        league: str = Query(""),
        time_str: str = Query(""),
        goals_only: bool = Query(False),
    ):
        time_filter = None
        if time_str.strip():
            _, _, _, time_filter = engine.parse_kombi_query(time_str.strip())

        league_filter = league.strip() if league.strip() else None
        result, actual_count = await asyncio.to_thread(
            engine.build_kombi_ticket, count, league_filter, goals_only, time_filter
        )
        return {"result": result, "actual_count": actual_count}

    @app.get("/api/value")
    async def api_value():
        result = await asyncio.to_thread(engine.scan_sharp_money)
        return {"result": result}

    return app


HTML_PAGE = r"""<!DOCTYPE html>
<html lang="de">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0" />
  <meta name="theme-color" content="#0b0f17" />
  <meta name="apple-mobile-web-app-capable" content="yes" />
  <title>Sporttip Profi-Kritiker & Analyse</title>
  <style>
    :root {
      --bg: #0b0f17;
      --card: #131a26;
      --card-hover: #1a2333;
      --border: #243044;
      --accent: #e11d48;
      --accent-soft: rgba(225, 29, 72, 0.15);
      --green: #10b981;
      --gold: #f59e0b;
      --text: #f1f5f9;
      --muted: #94a3b8;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
      padding-bottom: 80px;
    }
    header {
      background: linear-gradient(135deg, #111827 0%, #1e1b2e 100%);
      border-bottom: 1px solid var(--border);
      padding: 16px 20px;
      position: sticky;
      top: 0;
      z-index: 50;
    }
    .header-inner {
      max-width: 1050px;
      margin: 0 auto;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
    }
    .brand {
      display: flex;
      align-items: center;
      gap: 10px;
      font-weight: 800;
      font-size: 1.15rem;
      letter-spacing: -0.02em;
    }
    .brand-badge {
      background: var(--accent);
      color: #fff;
      font-size: 0.72rem;
      padding: 3px 8px;
      border-radius: 6px;
      text-transform: uppercase;
    }
    .status-pill {
      font-size: 0.78rem;
      color: var(--green);
      background: rgba(16, 185, 129, 0.12);
      border: 1px solid rgba(16, 185, 129, 0.3);
      padding: 4px 10px;
      border-radius: 999px;
      white-space: nowrap;
    }
    .nav-tabs {
      max-width: 1050px;
      margin: 14px auto 0;
      padding: 0 16px;
      display: flex;
      gap: 8px;
      overflow-x: auto;
    }
    .tab-btn {
      background: var(--card);
      color: var(--muted);
      border: 1px solid var(--border);
      padding: 10px 16px;
      border-radius: 10px;
      font-weight: 600;
      font-size: 0.9rem;
      cursor: pointer;
      white-space: nowrap;
      transition: all 0.15s;
    }
    .tab-btn.active {
      background: var(--accent);
      color: #fff;
      border-color: var(--accent);
    }
    main {
      max-width: 1050px;
      margin: 18px auto;
      padding: 0 16px;
    }
    .panel { display: none; }
    .panel.active { display: block; }
    .filter-bar {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
      gap: 10px;
      background: var(--card);
      padding: 14px;
      border-radius: 14px;
      border: 1px solid var(--border);
      margin-bottom: 18px;
    }
    label {
      display: block;
      font-size: 0.76rem;
      color: var(--muted);
      margin-bottom: 4px;
      font-weight: 600;
    }
    select, input[type="text"], input[type="number"] {
      width: 100%;
      background: #0b0f17;
      color: var(--text);
      border: 1px solid var(--border);
      padding: 10px 12px;
      border-radius: 9px;
      font-size: 0.92rem;
      outline: none;
    }
    select:focus, input:focus { border-color: var(--accent); }
    .btn {
      background: var(--accent);
      color: #fff;
      border: none;
      padding: 11px 16px;
      border-radius: 9px;
      font-weight: 700;
      font-size: 0.9rem;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
      transition: opacity 0.15s;
    }
    .btn:hover { opacity: 0.9; }
    .btn-secondary {
      background: #1e293b;
      border: 1px solid var(--border);
      color: var(--text);
    }
    .btn-sm { padding: 7px 12px; font-size: 0.82rem; }
    .matches-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(310px, 1fr));
      gap: 12px;
    }
    .match-card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 15px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      gap: 12px;
      transition: border-color 0.15s;
    }
    .match-card:hover { border-color: #3b4d6b; }
    .match-meta {
      display: flex;
      justify-content: space-between;
      font-size: 0.78rem;
      color: var(--muted);
      gap: 8px;
    }
    .match-teams {
      font-size: 1.05rem;
      font-weight: 700;
      margin: 4px 0;
    }
    .match-records {
      font-size: 0.8rem;
      color: var(--muted);
    }
    .result-box {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 18px;
      margin-top: 16px;
    }
    .result-section {
      background: #0d131f;
      border: 1px solid var(--border);
      border-radius: 11px;
      padding: 14px;
      margin-top: 12px;
    }
    .result-section h3 {
      font-size: 0.96rem;
      color: var(--gold);
      margin-bottom: 8px;
    }
    .odds-pills {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin: 10px 0;
    }
    .odd-pill {
      background: #0b0f17;
      border: 1px solid var(--border);
      padding: 6px 12px;
      border-radius: 8px;
      font-size: 0.86rem;
      font-weight: 600;
    }
    .formatted-text {
      font-size: 0.92rem;
      color: #e2e8f0;
      white-space: pre-line;
    }
    .loader {
      text-align: center;
      padding: 32px 16px;
      color: var(--muted);
      font-weight: 600;
    }
    .checkbox-row {
      display: flex;
      align-items: center;
      gap: 8px;
      padding-top: 22px;
      font-size: 0.88rem;
      cursor: pointer;
    }
    .slip-item {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      background: #0d131f;
      border: 1px solid var(--border);
      padding: 12px;
      border-radius: 10px;
      margin-bottom: 8px;
    }
    .modal-overlay {
      display: none;
      position: fixed;
      inset: 0;
      background: rgba(5, 8, 15, 0.84);
      z-index: 100;
      overflow-y: auto;
      padding: 20px 12px;
    }
    .modal-overlay.open { display: block; }
    .modal-card {
      max-width: 780px;
      margin: 0 auto;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 20px;
    }
    .modal-header {
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 12px;
      border-bottom: 1px solid var(--border);
      padding-bottom: 12px;
      margin-bottom: 14px;
    }
  </style>
</head>
<body>
  <header>
    <div class="header-inner">
      <div class="brand">
        <span>⚽ Sporttip Analyst</span>
        <span class="brand-badge">Swisslos DE</span>
      </div>
      <div class="status-pill">● 24/7 Cloud Live</div>
    </div>
  </header>

  <nav class="nav-tabs">
    <button class="tab-btn active" onclick="switchTab('spiele', this)">⚽ Spiele & Analyse</button>
    <button class="tab-btn" onclick="switchTab('kombi', this)">🎟️ Kombi-Generator</button>
    <button class="tab-btn" onclick="switchTab('value', this)">🔥 Sharp-Money Value</button>
    <button class="tab-btn" onclick="switchTab('merkzettel', this)">🧾 Merkzettel (<span id="slipCount">0</span>)</button>
  </nav>

  <main>
    <!-- TAB 1: SPIELE & ANALYSE -->
    <section id="tab-spiele" class="panel active">
      <div class="filter-bar">
        <div>
          <label>Zeitraum</label>
          <select id="daySelect" onchange="loadMatches()">
            <option value="0">Heute (bevorstehend)</option>
            <option value="1">Morgen</option>
            <option value="3">Nächste 3 Tage</option>
          </select>
        </div>
        <div>
          <label>Wettbewerb / Liga</label>
          <select id="leagueSelect" onchange="loadMatches()">
            <option value="">Alle Männer-Profi-Ligen</option>
          </select>
        </div>
        <div>
          <label>Team-Suche</label>
          <input type="text" id="teamSearch" placeholder="z. B. FC Basel, Arsenal..." onkeyup="debounceMatches()" />
        </div>
        <div style="display:flex; align-items:flex-end;">
          <button class="btn" style="width:100%;" onclick="loadMatches()">🔄 Aktualisieren</button>
        </div>
      </div>

      <div id="matchesContainer" class="matches-grid">
        <div class="loader">Lade bevorstehende Männer-Spiele...</div>
      </div>
    </section>

    <!-- TAB 2: KOMBI-GENERATOR -->
    <section id="tab-kombi" class="panel">
      <div class="filter-bar">
        <div>
          <label>Anzahl Spiele (2–15)</label>
          <input type="number" id="kombiCount" min="2" max="15" value="4" />
        </div>
        <div>
          <label>Wettbewerb (optional)</label>
          <input type="text" id="kombiLeague" placeholder="z. B. Champions League, Bundesliga" />
        </div>
        <div>
          <label>Anstosszeit (optional)</label>
          <input type="text" id="kombiTime" placeholder="z. B. 21 uhr, 15:30, ab 18 uhr" />
        </div>
        <label class="checkbox-row">
          <input type="checkbox" id="kombiGoalsOnly" />
          Nur Tor-Märkte (Over/Under, BTTS)
        </label>
      </div>
      <button class="btn" onclick="generateKombi()">🎟️ Sporttip-Kombi jetzt bauen</button>
      <div id="kombiResult"></div>
    </section>

    <!-- TAB 3: SHARP-MONEY VALUE -->
    <section id="tab-value" class="panel">
      <div class="result-box" style="margin-top:0;">
        <h2 style="font-size:1.1rem; margin-bottom:6px;">🔥 Pinnacle vs. Markt Value-Scanner</h2>
        <p style="color:var(--muted); font-size:0.88rem; margin-bottom:14px;">
          Vergleicht scharfe Profi-Quoten (Pinnacle) mit dem Gesamtmarkt und zeigt bevorstehende Spiele, bei denen Profi-Geld die Quote gedrückt hat.
        </p>
        <button class="btn" onclick="runValueScanner()">🔍 Jetzt nach Value-Quoten scannen</button>
        <div id="valueResult"></div>
      </div>
    </section>

    <!-- TAB 4: MERKZETTEL -->
    <section id="tab-merkzettel" class="panel">
      <div class="result-box" style="margin-top:0;">
        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; margin-bottom:14px;">
          <h2 style="font-size:1.1rem;">🧾 Mein Sporttip-Merkzettel</h2>
          <button class="btn btn-secondary btn-sm" onclick="clearSlip()">🗑️ Alle löschen</button>
        </div>
        <div id="slipItems"></div>
        <div style="display:grid; grid-template-columns: 1fr 1fr; gap:12px; margin-top:14px; padding-top:14px; border-top:1px solid var(--border);">
          <div>
            <label>Einsatz (CHF)</label>
            <input type="number" id="stakeInput" value="20" min="1" oninput="renderSlip()" />
          </div>
          <div style="display:flex; flex-direction:column; justify-content:center;">
            <span style="font-size:0.8rem; color:var(--muted);">Geschätzter Gewinn (CHF)</span>
            <strong id="payoutDisplay" style="font-size:1.2rem; color:var(--green);">0.00 CHF</strong>
          </div>
        </div>
      </div>
    </section>
  </main>

  <!-- ANALYSE MODAL -->
  <div id="analyseModal" class="modal-overlay" onclick="if(event.target===this) closeModal()">
    <div class="modal-card">
      <div class="modal-header">
        <div>
          <div id="modalLeague" style="font-size:0.8rem; color:var(--muted);"></div>
          <h2 id="modalTitle" style="font-size:1.2rem; margin-top:2px;">Spiel-Analyse</h2>
        </div>
        <button class="btn btn-secondary btn-sm" onclick="closeModal()">✕ Schliessen</button>
      </div>
      <div id="modalBody"></div>
    </div>
  </div>

  <script>
    let searchTimer = null;
    let betSlip = JSON.parse(localStorage.getItem("sporttip_slip") || "[]");

    function switchTab(tabId, btnEl) {
      document.querySelectorAll(".panel").forEach(p => p.classList.remove("active"));
      document.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
      document.getElementById("tab-" + tabId).classList.add("active");
      btnEl.classList.add("active");
      if (tabId === "merkzettel") renderSlip();
    }

    function debounceMatches() {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(loadMatches, 350);
    }

    function escapeHtml(str) {
      return String(str || "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
    }

    function formatMarkdownLite(text) {
      return escapeHtml(text)
        .replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>")
        .replace(/\*(.*?)\*/g, "<em>$1</em>");
    }

    async function loadMatches() {
      const days = document.getElementById("daySelect").value;
      const leagueSelect = document.getElementById("leagueSelect");
      const currentLeague = leagueSelect.value;
      const q = document.getElementById("teamSearch").value.trim();
      const container = document.getElementById("matchesContainer");
      container.innerHTML = '<div class="loader">Suche bevorstehende Männer-Profi-Spiele...</div>';

      try {
        const res = await fetch(`/api/matches?days=${encodeURIComponent(days)}&league=${encodeURIComponent(currentLeague)}&q=${encodeURIComponent(q)}`);
        const json = await res.json();

        // Wettbewerbe im Dropdown aktualisieren
        if (json.leagues && json.leagues.length > 0) {
          const existing = leagueSelect.value;
          leagueSelect.innerHTML = '<option value="">Alle Männer-Profi-Ligen</option>';
          json.leagues.forEach(l => {
            const opt = document.createElement("option");
            opt.value = l;
            opt.textContent = l;
            if (l === existing) opt.selected = true;
            leagueSelect.appendChild(opt);
          });
        }

        if (!json.matches || json.matches.length === 0) {
          container.innerHTML = '<div class="loader">Keine bevorstehenden Männer-Spiele für diesen Filter gefunden.</div>';
          return;
        }

        container.innerHTML = "";
        json.matches.forEach(m => {
          const card = document.createElement("div");
          card.className = "match-card";
          const recText = (m.home_record || m.away_record)
            ? `Bilanz: ${escapeHtml(m.home_record || "-")} vs. ${escapeHtml(m.away_record || "-")}`
            : "Sporttip Männer-Wettbewerb";

          card.innerHTML = `
            <div>
              <div class="match-meta">
                <span>🏆 ${escapeHtml(m.league)}</span>
                <span>🕒 ${escapeHtml(m.kickoff)}</span>
              </div>
              <div class="match-teams">${escapeHtml(m.match)}</div>
              <div class="match-records">${recText}</div>
            </div>
            <button class="btn btn-sm" data-team="${encodeURIComponent(m.raw_home)}">🧠 Profi-Kritik & Sporttip-Tipps</button>
          `;
          card.querySelector("button").addEventListener("click", function () {
            openAnalyse(decodeURIComponent(this.getAttribute("data-team")), m.match, m.league);
          });
          container.appendChild(card);
        });
      } catch (err) {
        container.innerHTML = '<div class="loader">Fehler beim Laden der Spiele. Bitte kurz neu laden.</div>';
      }
    }

    async function openAnalyse(teamQuery, matchTitle, leagueTitle) {
      const modal = document.getElementById("analyseModal");
      const body = document.getElementById("modalBody");
      document.getElementById("modalTitle").textContent = matchTitle;
      document.getElementById("modalLeague").textContent = leagueTitle;
      body.innerHTML = '<div class="loader">🧠 KI-Kritiker prüft Quoten, Form, Kader & Sporttip-Märkte...</div>';
      modal.classList.add("open");

      try {
        const res = await fetch(`/api/analyse?team=${encodeURIComponent(teamQuery)}`);
        const json = await res.json();
        if (json.error) {
          body.innerHTML = `<div class="loader">${escapeHtml(json.error)}</div>`;
          return;
        }

        const d = json.data;
        const odds = d.best_odds || {};
        const tot = d.totals_odds || {};
        const oddsHtml = odds["1"] > 0
          ? `<div class="odd-pill">1: <strong>${odds["1"]}</strong></div>
             <div class="odd-pill">X: <strong>${odds["X"]}</strong></div>
             <div class="odd-pill">2: <strong>${odds["2"]}</strong></div>`
          : `<div class="odd-pill">1X2-Quoten folgen</div>`;
        const totHtml = tot.over > 0
          ? `<div class="odd-pill">Over ${tot.line}: <strong>${tot.over}</strong></div>
             <div class="odd-pill">Under ${tot.line}: <strong>${tot.under}</strong></div>`
          : "";

        body.innerHTML = `
          <div style="font-size:0.85rem; color:var(--muted);">🕒 Anstoss: ${escapeHtml(d.kickoff)}</div>
          <div class="odds-pills">${oddsHtml}${totHtml}</div>

          <div class="result-section">
            <h3>🔍 Gnadenloser Kritiker-Check & Quoten-Analyse</h3>
            <div class="formatted-text">${formatMarkdownLite(json.analysis)}</div>
          </div>

          <div class="result-section">
            <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; margin-bottom:8px;">
              <h3 style="margin:0;">🎯 Beste Sporttip-Märkte</h3>
              <button class="btn btn-secondary btn-sm" id="addSlipBtn">+ Auf Merkzettel</button>
            </div>
            <div class="formatted-text">${formatMarkdownLite(json.bets)}</div>
          </div>

          <div class="result-section">
            <h3>⚽ Sporttip: Spieler erzielt ein Tor</h3>
            <div class="formatted-text">${formatMarkdownLite(json.goal_players)}</div>
          </div>

          <div class="result-section">
            <h3>👟 Sporttip: Spieler Torvorlagen</h3>
            <div class="formatted-text">${formatMarkdownLite(json.assist_players)}</div>
          </div>
        `;

        document.getElementById("addSlipBtn").addEventListener("click", () => {
          const firstLine = (json.bets || "").split("\n").find(l => l.trim().length > 4) || "Sporttip Empfehlung";
          addToSlip(d.match, firstLine.replace(/\*\*/g, ""), 1.85);
        });
      } catch (e) {
        body.innerHTML = '<div class="loader">Verbindungsfehler bei der Analyse. Bitte erneut versuchen.</div>';
      }
    }

    function closeModal() {
      document.getElementById("analyseModal").classList.remove("open");
    }

    async function generateKombi() {
      const count = document.getElementById("kombiCount").value;
      const league = document.getElementById("kombiLeague").value;
      const timeStr = document.getElementById("kombiTime").value;
      const goalsOnly = document.getElementById("kombiGoalsOnly").checked;
      const box = document.getElementById("kombiResult");
      box.innerHTML = '<div class="loader">🎟️ Baue deine Sporttip-Kombiwette...</div>';

      try {
        const res = await fetch(
          `/api/kombi?count=${encodeURIComponent(count)}&league=${encodeURIComponent(league)}&time_str=${encodeURIComponent(timeStr)}&goals_only=${goalsOnly}`
        );
        const json = await res.json();
        box.innerHTML = `
          <div class="result-box">
            <div class="formatted-text">${formatMarkdownLite(json.result)}</div>
          </div>
        `;
      } catch (e) {
        box.innerHTML = '<div class="loader">Fehler beim Erstellen der Kombi.</div>';
      }
    }

    async function runValueScanner() {
      const box = document.getElementById("valueResult");
      box.innerHTML = '<div class="loader">🔥 Scanne Quotenbewegungen bei Pinnacle & Markt...</div>';
      try {
        const res = await fetch("/api/value");
        const json = await res.json();
        box.innerHTML = `
          <div class="result-section">
            <div class="formatted-text">${formatMarkdownLite(json.result)}</div>
          </div>
        `;
      } catch (e) {
        box.innerHTML = '<div class="loader">Fehler beim Value-Scan.</div>';
      }
    }

    function updateSlipBadge() {
      document.getElementById("slipCount").textContent = betSlip.length;
    }

    function addToSlip(match, pick, odd) {
      betSlip.push({ match, pick, odd: Number(odd) || 1.80 });
      localStorage.setItem("sporttip_slip", JSON.stringify(betSlip));
      updateSlipBadge();
      alert("Zum Sporttip-Merkzettel hinzugefügt!");
    }

    function removeFromSlip(idx) {
      betSlip.splice(idx, 1);
      localStorage.setItem("sporttip_slip", JSON.stringify(betSlip));
      updateSlipBadge();
      renderSlip();
    }

    function clearSlip() {
      betSlip = [];
      localStorage.setItem("sporttip_slip", JSON.stringify(betSlip));
      updateSlipBadge();
      renderSlip();
    }

    function renderSlip() {
      const container = document.getElementById("slipItems");
      const stake = Number(document.getElementById("stakeInput").value) || 0;
      if (betSlip.length === 0) {
        container.innerHTML = '<p style="color:var(--muted); font-size:0.9rem;">Noch keine Tipps gespeichert. Öffne bei einem Spiel die Analyse und klicke auf «+ Auf Merkzettel».</p>';
        document.getElementById("payoutDisplay").textContent = "0.00 CHF";
        return;
      }

      let totalOdd = 1.0;
      container.innerHTML = "";
      betSlip.forEach((item, idx) => {
        totalOdd *= item.odd;
        const row = document.createElement("div");
        row.className = "slip-item";
        row.innerHTML = `
          <div>
            <strong>${escapeHtml(item.match)}</strong>
            <div style="font-size:0.85rem; color:var(--muted);">${escapeHtml(item.pick)}</div>
          </div>
          <div style="display:flex; align-items:center; gap:8px;">
            <input type="number" step="0.05" value="${item.odd}" style="width:76px;" onchange="updateOdd(${idx}, this.value)" />
            <button class="btn btn-secondary btn-sm" onclick="removeFromSlip(${idx})">✕</button>
          </div>
        `;
        container.appendChild(row);
      });

      const payout = (stake * totalOdd).toFixed(2);
      document.getElementById("payoutDisplay").textContent = `${payout} CHF (Quote ${totalOdd.toFixed(2)})`;
    }

    function updateOdd(idx, newVal) {
      betSlip[idx].odd = Number(newVal) || 1.0;
      localStorage.setItem("sporttip_slip", JSON.stringify(betSlip));
      renderSlip();
    }

    updateSlipBadge();
    loadMatches();
  </script>
</body>
</html>
"""
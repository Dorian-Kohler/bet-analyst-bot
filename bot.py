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
                "home_logo": g.get("home_logo", ""),
                "away_logo": g.get("away_logo", ""),
                "home_color": g.get("home_color", "#e11d48"),
                "away_color": g.get("away_color", "#3b82f6"),
                "venue_name": g.get("venue_name", ""),
                "venue_city": g.get("venue_city", ""),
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
  <meta name="theme-color" content="#070b12" />
  <meta name="apple-mobile-web-app-capable" content="yes" />
  <title>Sporttip Profi-Kritiker & Match-Center</title>
  <style>
    :root {
      --bg: #070b12;
      --surface: #0f1623;
      --surface-2: #151f30;
      --border: rgba(148, 163, 184, 0.14);
      --border-strong: rgba(148, 163, 184, 0.28);
      --accent: #e11d48;
      --accent-glow: rgba(225, 29, 72, 0.32);
      --green: #10b981;
      --gold: #f59e0b;
      --text: #f8fafc;
      --muted: #94a3b8;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
      background: radial-gradient(circle at top center, #111b2e 0%, var(--bg) 52%);
      color: var(--text);
      line-height: 1.5;
      min-height: 100vh;
      padding-bottom: 90px;
    }

    /* HEADER */
    header {
      background: rgba(7, 11, 18, 0.82);
      backdrop-filter: blur(14px);
      -webkit-backdrop-filter: blur(14px);
      border-bottom: 1px solid var(--border);
      padding: 14px 20px;
      position: sticky;
      top: 0;
      z-index: 40;
    }
    .header-inner {
      max-width: 1120px;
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
      font-size: 1.18rem;
      letter-spacing: -0.02em;
    }
    .brand-icon {
      width: 34px;
      height: 34px;
      border-radius: 10px;
      background: linear-gradient(135deg, #e11d48, #9f1239);
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 1.1rem;
      box-shadow: 0 4px 14px var(--accent-glow);
    }
    .brand-badge {
      background: rgba(225, 29, 72, 0.16);
      color: #fda4af;
      border: 1px solid rgba(225, 29, 72, 0.35);
      font-size: 0.7rem;
      padding: 2px 8px;
      border-radius: 6px;
      text-transform: uppercase;
      letter-spacing: 0.04em;
    }
    .status-pill {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      font-size: 0.78rem;
      font-weight: 600;
      color: #6ee7b7;
      background: rgba(16, 185, 129, 0.12);
      border: 1px solid rgba(16, 185, 129, 0.3);
      padding: 5px 11px;
      border-radius: 999px;
      white-space: nowrap;
    }
    .pulse-dot {
      width: 7px;
      height: 7px;
      border-radius: 50%;
      background: #10b981;
      box-shadow: 0 0 8px #10b981;
    }

    /* NAVIGATION */
    .nav-tabs {
      max-width: 1120px;
      margin: 16px auto 0;
      padding: 0 16px;
      display: flex;
      gap: 8px;
      overflow-x: auto;
      scrollbar-width: none;
    }
    .nav-tabs::-webkit-scrollbar { display: none; }
    .tab-btn {
      background: var(--surface);
      color: var(--muted);
      border: 1px solid var(--border);
      padding: 10px 18px;
      border-radius: 12px;
      font-weight: 700;
      font-size: 0.88rem;
      cursor: pointer;
      white-space: nowrap;
      transition: all 0.18s ease;
    }
    .tab-btn:hover {
      color: var(--text);
      border-color: var(--border-strong);
    }
    .tab-btn.active {
      background: linear-gradient(135deg, #e11d48, #be123c);
      color: #fff;
      border-color: transparent;
      box-shadow: 0 6px 18px var(--accent-glow);
    }

    /* LAYOUT */
    main {
      max-width: 1120px;
      margin: 18px auto;
      padding: 0 16px;
    }
    .panel { display: none; animation: fadeIn 0.2s ease; }
    .panel.active { display: block; }
    @keyframes fadeIn { from { opacity: 0; transform: translateY(4px); } to { opacity: 1; transform: translateY(0); } }

    .filter-bar {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
      gap: 12px;
      background: var(--surface);
      padding: 16px;
      border-radius: 16px;
      border: 1px solid var(--border);
      margin-bottom: 20px;
      box-shadow: 0 8px 24px rgba(0, 0, 0, 0.25);
    }
    label {
      display: block;
      font-size: 0.74rem;
      color: var(--muted);
      margin-bottom: 5px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.04em;
    }
    select, input[type="text"], input[type="number"] {
      width: 100%;
      background: #080d16;
      color: var(--text);
      border: 1px solid var(--border);
      padding: 11px 13px;
      border-radius: 10px;
      font-size: 0.92rem;
      outline: none;
      transition: border-color 0.15s;
    }
    select:focus, input:focus { border-color: var(--accent); }

    .btn {
      background: linear-gradient(135deg, #e11d48, #be123c);
      color: #fff;
      border: none;
      padding: 11px 18px;
      border-radius: 10px;
      font-weight: 700;
      font-size: 0.9rem;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 7px;
      transition: transform 0.12s, box-shadow 0.15s;
      box-shadow: 0 4px 14px rgba(225, 29, 72, 0.25);
    }
    .btn:hover {
      transform: translateY(-1px);
      box-shadow: 0 6px 20px rgba(225, 29, 72, 0.38);
    }
    .btn-secondary {
      background: var(--surface-2);
      border: 1px solid var(--border-strong);
      color: var(--text);
      box-shadow: none;
    }
    .btn-secondary:hover {
      background: #1e293b;
      box-shadow: none;
    }
    .btn-sm { padding: 8px 13px; font-size: 0.82rem; border-radius: 9px; }

    /* MATCH CARDS */
    .matches-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(330px, 1fr));
      gap: 14px;
    }
    .match-card {
      position: relative;
      overflow: hidden;
      background: linear-gradient(180deg, var(--surface) 0%, #0b111d 100%);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 16px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      gap: 14px;
      transition: transform 0.16s ease, border-color 0.16s ease, box-shadow 0.16s ease;
    }
    .match-card::before {
      content: "";
      position: absolute;
      top: 0; left: 0; right: 0;
      height: 3px;
      background: linear-gradient(90deg, var(--club-home, #e11d48), var(--club-away, #3b82f6));
      opacity: 0.85;
    }
    .match-card:hover {
      transform: translateY(-2px);
      border-color: var(--border-strong);
      box-shadow: 0 12px 28px rgba(0, 0, 0, 0.35);
    }
    .match-meta {
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 0.76rem;
      color: var(--muted);
      gap: 8px;
    }
    .kickoff-badge {
      background: rgba(255, 255, 255, 0.06);
      color: #e2e8f0;
      padding: 3px 8px;
      border-radius: 6px;
      font-weight: 700;
      white-space: nowrap;
    }
    .teams-showcase {
      display: flex;
      flex-direction: column;
      gap: 9px;
      margin: 2px 0;
    }
    .team-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
    }
    .team-left {
      display: flex;
      align-items: center;
      gap: 10px;
      min-width: 0;
    }
    .team-crest {
      width: 28px;
      height: 28px;
      object-fit: contain;
      flex-shrink: 0;
      filter: drop-shadow(0 2px 4px rgba(0,0,0,0.4));
    }
    .crest-fallback {
      width: 28px;
      height: 28px;
      border-radius: 50%;
      background: rgba(255,255,255,0.08);
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 0.75rem;
      font-weight: 800;
      color: var(--muted);
      flex-shrink: 0;
    }
    .team-name {
      font-size: 1rem;
      font-weight: 700;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .team-rec {
      font-size: 0.75rem;
      color: var(--muted);
      background: rgba(255,255,255,0.04);
      padding: 2px 7px;
      border-radius: 5px;
      flex-shrink: 0;
    }
    .stadium-line {
      font-size: 0.77rem;
      color: var(--muted);
      display: flex;
      align-items: center;
      gap: 5px;
      padding-top: 8px;
      border-top: 1px solid rgba(148, 163, 184, 0.08);
    }

    /* RESULT BOXES */
    .result-box {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 20px;
      margin-top: 16px;
    }
    .result-section {
      background: #0a101b;
      border: 1px solid var(--border);
      border-radius: 13px;
      padding: 16px;
      margin-top: 14px;
    }
    .result-section h3 {
      font-size: 0.96rem;
      color: var(--gold);
      margin-bottom: 10px;
      display: flex;
      align-items: center;
      gap: 6px;
    }
    .formatted-text {
      font-size: 0.92rem;
      color: #e2e8f0;
      line-height: 1.62;
    }
    .formatted-text p { margin-bottom: 8px; }
    .formatted-text p:last-child { margin-bottom: 0; }
    .badge-safe {
      background: rgba(16, 185, 129, 0.16);
      color: #6ee7b7;
      border: 1px solid rgba(16, 185, 129, 0.35);
      padding: 1px 7px;
      border-radius: 6px;
      font-size: 0.8rem;
      font-weight: 700;
    }
    .badge-mid {
      background: rgba(245, 158, 11, 0.16);
      color: #fcd34d;
      border: 1px solid rgba(245, 158, 11, 0.35);
      padding: 1px 7px;
      border-radius: 6px;
      font-size: 0.8rem;
      font-weight: 700;
    }
    .badge-risk {
      background: rgba(239, 68, 68, 0.16);
      color: #fca5a5;
      border: 1px solid rgba(239, 68, 68, 0.35);
      padding: 1px 7px;
      border-radius: 6px;
      font-size: 0.8rem;
      font-weight: 700;
    }

    /* SPORTTIP BET CARDS INSIDE MODAL */
    .bet-pick-card {
      background: linear-gradient(135deg, #101929 0%, #0d1422 100%);
      border: 1px solid var(--border-strong);
      border-left: 3px solid var(--green);
      border-radius: 11px;
      padding: 12px 14px;
      margin-bottom: 10px;
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 12px;
    }
    .bet-pick-card:last-child { margin-bottom: 0; }

    /* STADIUM HERO MODAL */
    .modal-overlay {
      display: none;
      position: fixed;
      inset: 0;
      background: rgba(3, 6, 12, 0.86);
      backdrop-filter: blur(8px);
      -webkit-backdrop-filter: blur(8px);
      z-index: 100;
      overflow-y: auto;
      padding: 16px 12px 40px;
    }
    .modal-overlay.open { display: block; }
    .modal-card {
      max-width: 820px;
      margin: 0 auto;
      background: var(--surface);
      border: 1px solid var(--border-strong);
      border-radius: 20px;
      overflow: hidden;
      box-shadow: 0 24px 60px rgba(0, 0, 0, 0.65);
    }
    .stadium-hero {
      position: relative;
      min-height: 235px;
      background: #090e18;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      padding: 18px 20px 22px;
      overflow: hidden;
    }
    .stadium-bg-img {
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
      object-fit: cover;
      object-position: center;
      filter: brightness(0.45) contrast(1.08);
      transform: scale(1.02);
    }
    .stadium-gradient-overlay {
      position: absolute;
      inset: 0;
      background:
        radial-gradient(circle at 20% 20%, var(--hero-accent, rgba(225,29,72,0.35)), transparent 60%),
        linear-gradient(180deg, rgba(7,11,18,0.45) 0%, rgba(15,22,35,0.96) 100%);
    }
    .hero-top-bar {
      position: relative;
      z-index: 2;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      flex-wrap: wrap;
    }
    .stadium-pill {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      background: rgba(7, 11, 18, 0.72);
      backdrop-filter: blur(8px);
      border: 1px solid rgba(255, 255, 255, 0.16);
      color: #f1f5f9;
      font-size: 0.78rem;
      font-weight: 600;
      padding: 5px 12px;
      border-radius: 999px;
    }
    .hero-matchup {
      position: relative;
      z-index: 2;
      display: grid;
      grid-template-columns: 1fr auto 1fr;
      align-items: center;
      gap: 14px;
      margin-top: 22px;
      text-align: center;
    }
    .hero-team {
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 8px;
    }
    .hero-crest {
      width: 62px;
      height: 62px;
      object-fit: contain;
      filter: drop-shadow(0 6px 16px rgba(0, 0, 0, 0.65));
    }
    .hero-crest-fallback {
      width: 62px;
      height: 62px;
      border-radius: 50%;
      background: rgba(255,255,255,0.1);
      border: 1px solid rgba(255,255,255,0.2);
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 1.3rem;
      font-weight: 800;
    }
    .hero-team-name {
      font-size: 1.08rem;
      font-weight: 800;
      text-shadow: 0 2px 10px rgba(0,0,0,0.8);
    }
    .hero-center-vs {
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 4px;
    }
    .vs-circle {
      background: rgba(255, 255, 255, 0.1);
      border: 1px solid rgba(255, 255, 255, 0.22);
      padding: 5px 12px;
      border-radius: 999px;
      font-size: 0.78rem;
      font-weight: 800;
      letter-spacing: 0.08em;
    }
    .hero-kickoff {
      font-size: 0.78rem;
      color: #cbd5e1;
      font-weight: 600;
    }
    .modal-content-pad {
      padding: 16px 20px 22px;
    }

    /* CLICKABLE ODDS STRIP */
    .odds-strip {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(105px, 1fr));
      gap: 8px;
      margin-bottom: 6px;
    }
    .odd-btn {
      background: #090e18;
      border: 1px solid var(--border-strong);
      border-radius: 10px;
      padding: 8px 10px;
      color: var(--text);
      cursor: pointer;
      text-align: center;
      transition: all 0.14s;
    }
    .odd-btn:hover {
      border-color: var(--green);
      background: rgba(16, 185, 129, 0.1);
    }
    .odd-btn span {
      display: block;
      font-size: 0.72rem;
      color: var(--muted);
    }
    .odd-btn strong {
      font-size: 0.98rem;
      color: #fff;
    }

    .loader {
      text-align: center;
      padding: 36px 16px;
      color: var(--muted);
      font-weight: 600;
    }
    .checkbox-row {
      display: flex;
      align-items: center;
      gap: 8px;
      padding-top: 24px;
      font-size: 0.88rem;
      cursor: pointer;
    }
    .slip-item {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      background: #0a101b;
      border: 1px solid var(--border);
      padding: 12px 14px;
      border-radius: 11px;
      margin-bottom: 8px;
    }

    @media (max-width: 560px) {
      .hero-crest { width: 48px; height: 48px; }
      .hero-team-name { font-size: 0.94rem; }
      .stadium-hero { min-height: 205px; padding: 14px; }
      .modal-content-pad { padding: 14px; }
    }
  </style>
</head>
<body>
  <header>
    <div class="header-inner">
      <div class="brand">
        <div class="brand-icon">⚽</div>
        <span>Sporttip Analyst</span>
        <span class="brand-badge">Swisslos DE</span>
      </div>
      <div class="status-pill"><span class="pulse-dot"></span> 24/7 Live</div>
    </div>
  </header>

  <nav class="nav-tabs">
    <button class="tab-btn active" onclick="switchTab('spiele', this)">⚽ Spiele & Match-Center</button>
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
        <h2 style="font-size:1.12rem; margin-bottom:6px;">🔥 Pinnacle vs. Markt Value-Scanner</h2>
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
          <h2 style="font-size:1.12rem;">🧾 Mein Sporttip-Merkzettel</h2>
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
            <strong id="payoutDisplay" style="font-size:1.25rem; color:var(--green);">0.00 CHF</strong>
          </div>
        </div>
      </div>
    </section>
  </main>

  <!-- STADIUM HERO ANALYSE MODAL -->
  <div id="analyseModal" class="modal-overlay" onclick="if(event.target===this) closeModal()">
    <div class="modal-card" id="modalCard"></div>
  </div>

  <script>
    let searchTimer = null;
    let betSlip = JSON.parse(localStorage.getItem("sporttip_slip") || "[]");

    // Fallback SVG-Nachtstadion falls ein Verein kein Wikipedia/ESPN-Stadionbild hat
    const DEFAULT_STADIUM_SVG = "data:image/svg+xml;utf8," + encodeURIComponent(`
      <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 420">
        <defs>
          <radialGradient id="fl1" cx="20%" cy="15%" r="55%">
            <stop offset="0%" stop-color="#ffffff" stop-opacity="0.32"/>
            <stop offset="100%" stop-color="#090e18" stop-opacity="0"/>
          </radialGradient>
          <radialGradient id="fl2" cx="80%" cy="15%" r="55%">
            <stop offset="0%" stop-color="#ffffff" stop-opacity="0.32"/>
            <stop offset="100%" stop-color="#090e18" stop-opacity="0"/>
          </radialGradient>
          <linearGradient id="pitch" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#064e3b" stop-opacity="0.45"/>
            <stop offset="100%" stop-color="#022c22" stop-opacity="0.9"/>
          </linearGradient>
        </defs>
        <rect width="1200" height="420" fill="#090e18"/>
        <ellipse cx="600" cy="270" rx="560" ry="165" fill="none" stroke="#334155" stroke-width="26"/>
        <ellipse cx="600" cy="285" rx="480" ry="130" fill="url(#pitch)" stroke="#10b981" stroke-opacity="0.35" stroke-width="2"/>
        <line x1="600" y1="155" x2="600" y2="415" stroke="#10b981" stroke-opacity="0.25" stroke-width="2"/>
        <circle cx="600" cy="285" r="55" fill="none" stroke="#10b981" stroke-opacity="0.25" stroke-width="2"/>
        <rect width="1200" height="420" fill="url(#fl1)"/>
        <rect width="1200" height="420" fill="url(#fl2)"/>
      </svg>
    `);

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

    function formatRichText(text) {
      const lines = String(text || "").split("\n").filter(l => l.trim() !== "");
      return lines.map(line => {
        let html = escapeHtml(line)
          .replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>")
          .replace(/\*(.*?)\*/g, "<em>$1</em>")
          .replace(/🟢 Eher sicher/g, '<span class="badge-safe">🟢 Eher sicher</span>')
          .replace(/🟡 Mittel/g, '<span class="badge-mid">🟡 Mittel</span>')
          .replace(/🔴 Eher unsicher/g, '<span class="badge-risk">🔴 Eher unsicher</span>');
        return `<p>${html}</p>`;
      }).join("");
    }

    function renderCrestHtml(logoUrl, teamName, large = false) {
      const initials = escapeHtml((teamName || "?").replace(/^FC\s+|^BSC\s+|^AS\s+|^AC\s+/i, "").slice(0, 2).toUpperCase());
      const clsImg = large ? "hero-crest" : "team-crest";
      const clsFb = large ? "hero-crest-fallback" : "crest-fallback";
      if (!logoUrl) {
        return `<div class="${clsFb}">${initials}</div>`;
      }
      return `<img class="${clsImg}" src="${escapeHtml(logoUrl)}" alt="" onerror="this.outerHTML='<div class=\\'${clsFb}\\'>${initials}</div>'" />`;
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
          card.style.setProperty("--club-home", m.home_color || "#e11d48");
          card.style.setProperty("--club-away", m.away_color || "#3b82f6");

          const stadiumLabel = m.venue_name
            ? `🏟️ ${escapeHtml(m.venue_name)}${m.venue_city ? " (" + escapeHtml(m.venue_city) + ")" : ""}`
            : `🏟️ Heimspiel ${escapeHtml(m.home_team)}`;

          card.innerHTML = `
            <div>
              <div class="match-meta">
                <span>🏆 ${escapeHtml(m.league)}</span>
                <span class="kickoff-badge">🕒 ${escapeHtml(m.kickoff)}</span>
              </div>
              <div class="teams-showcase" style="margin-top:12px;">
                <div class="team-row">
                  <div class="team-left">
                    ${renderCrestHtml(m.home_logo, m.home_team, false)}
                    <span class="team-name">${escapeHtml(m.home_team)}</span>
                  </div>
                  ${m.home_record ? `<span class="team-rec">${escapeHtml(m.home_record)}</span>` : ""}
                </div>
                <div class="team-row">
                  <div class="team-left">
                    ${renderCrestHtml(m.away_logo, m.away_team, false)}
                    <span class="team-name">${escapeHtml(m.away_team)}</span>
                  </div>
                  ${m.away_record ? `<span class="team-rec">${escapeHtml(m.away_record)}</span>` : ""}
                </div>
              </div>
            </div>
            <div>
              <div class="stadium-line">${stadiumLabel}</div>
              <button class="btn btn-sm" style="width:100%; margin-top:10px;">🧠 Match-Center & Sporttip-Analyse</button>
            </div>
          `;
          card.querySelector("button").addEventListener("click", () => {
            openAnalyse(m);
          });
          container.appendChild(card);
        });
      } catch (err) {
        container.innerHTML = '<div class="loader">Fehler beim Laden der Spiele. Bitte kurz neu laden.</div>';
      }
    }

    function renderModalHero(info, stadiumObj = null) {
      const st = stadiumObj || {};
      const stName = st.name || info.venue_name || `Heimstadion ${info.home_team}`;
      const stCity = st.city || info.venue_city || "";
      const stCap = st.capacity ? ` • ${Number(st.capacity).toLocaleString("de-CH")} Plätze` : "";
      const bgUrl = st.image_url || DEFAULT_STADIUM_SVG;

      return `
        <div class="stadium-hero" style="--hero-accent: ${escapeHtml(info.home_color || "#e11d48")}55;">
          <img class="stadium-bg-img" src="${escapeHtml(bgUrl)}" alt="Stadion" onerror="this.src='${DEFAULT_STADIUM_SVG}'" />
          <div class="stadium-gradient-overlay"></div>

          <div class="hero-top-bar">
            <div class="stadium-pill">🏟️ ${escapeHtml(stName)}${stCity ? " • " + escapeHtml(stCity) : ""}${escapeHtml(stCap)}</div>
            <button class="btn btn-secondary btn-sm" onclick="closeModal()">✕ Schliessen</button>
          </div>

          <div class="hero-matchup">
            <div class="hero-team">
              ${renderCrestHtml(info.home_logo, info.home_team, true)}
              <div class="hero-team-name">${escapeHtml(info.home_team)}</div>
            </div>
            <div class="hero-center-vs">
              <div class="vs-circle">VS</div>
              <div class="hero-kickoff">${escapeHtml(info.kickoff || "")}</div>
              <div style="font-size:0.72rem; color:#94a3b8;">${escapeHtml(info.league || "")}</div>
            </div>
            <div class="hero-team">
              ${renderCrestHtml(info.away_logo, info.away_team, true)}
              <div class="hero-team-name">${escapeHtml(info.away_team)}</div>
            </div>
          </div>
        </div>
      `;
    }

    function parseBetCards(betsText, matchName) {
      const blocks = String(betsText || "").split(/(?=1️⃣|2️⃣|3️⃣)/).map(b => b.trim()).filter(Boolean);
      if (blocks.length === 0) {
        return `<div class="formatted-text">${formatRichText(betsText)}</div>`;
      }
      return blocks.map((blk, i) => {
        const cleanLabel = blk.split("\n")[0].replace(/\*\*/g, "").replace(/^[1-3]️⃣\s*/, "").trim();
        return `
          <div class="bet-pick-card">
            <div class="formatted-text" style="flex:1;">${formatRichText(blk)}</div>
            <button class="btn btn-secondary btn-sm" onclick="addToSlip('${escapeHtml(matchName).replace(/'/g, "\\'")}', '${escapeHtml(cleanLabel).replace(/'/g, "\\'")}', 1.85)">+ Schein</button>
          </div>
        `;
      }).join("");
    }

    async function openAnalyse(matchPreview) {
      const modal = document.getElementById("analyseModal");
      const card = document.getElementById("modalCard");

      card.innerHTML = `
        ${renderModalHero(matchPreview, null)}
        <div class="modal-content-pad">
          <div class="loader">🧠 Lade Stadion-Details, Live-Quoten & Sporttip-Profi-Kritik...</div>
        </div>
      `;
      modal.classList.add("open");

      try {
        const res = await fetch(`/api/analyse?team=${encodeURIComponent(matchPreview.raw_home)}`);
        const json = await res.json();
        if (json.error) {
          card.innerHTML = `
            ${renderModalHero(matchPreview, null)}
            <div class="modal-content-pad"><div class="loader">${escapeHtml(json.error)}</div></div>
          `;
          return;
        }

        const d = json.data;
        const odds = d.best_odds || {};
        const tot = d.totals_odds || {};
        const mEsc = escapeHtml(d.match).replace(/'/g, "\\'");

        let oddsHtml = "";
        if (odds["1"] > 0) {
          oddsHtml += `
            <button class="odd-btn" onclick="addToSlip('${mEsc}', 'Endergebnis: Sieg ${escapeHtml(d.home_team).replace(/'/g, "\\'")}', ${odds['1']})">
              <span>1 • ${escapeHtml(d.home_team)}</span>
              <strong>${odds["1"]}</strong>
            </button>
            <button class="odd-btn" onclick="addToSlip('${mEsc}', 'Endergebnis: Unentschieden (X)', ${odds['X']})">
              <span>X • Remis</span>
              <strong>${odds["X"]}</strong>
            </button>
            <button class="odd-btn" onclick="addToSlip('${mEsc}', 'Endergebnis: Sieg ${escapeHtml(d.away_team).replace(/'/g, "\\'")}', ${odds['2']})">
              <span>2 • ${escapeHtml(d.away_team)}</span>
              <strong>${odds["2"]}</strong>
            </button>
          `;
        }
        if (tot.over > 0) {
          oddsHtml += `
            <button class="odd-btn" onclick="addToSlip('${mEsc}', 'Over ${tot.line} Tore', ${tot.over})">
              <span>Over ${tot.line} Tore</span>
              <strong>${tot.over}</strong>
            </button>
            <button class="odd-btn" onclick="addToSlip('${mEsc}', 'Under ${tot.line} Tore', ${tot.under})">
              <span>Under ${tot.line} Tore</span>
              <strong>${tot.under}</strong>
            </button>
          `;
        }

        card.innerHTML = `
          ${renderModalHero(d, d.stadium)}
          <div class="modal-content-pad">
            ${oddsHtml ? `<div style="font-size:0.75rem; color:var(--muted); margin-bottom:6px; font-weight:700;">💰 MARKT-QUOTEN (KLICKEN FÜR MERKZETTEL)</div><div class="odds-strip">${oddsHtml}</div>` : ""}

            <div class="result-section">
              <h3>🔍 Gnadenloser Kritiker-Check & Quoten-Analyse</h3>
              <div class="formatted-text">${formatRichText(json.analysis)}</div>
            </div>

            <div class="result-section">
              <h3>🎯 Beste Sporttip-Märkte</h3>
              ${parseBetCards(json.bets, d.match)}
            </div>

            <div class="result-section">
              <h3>⚽ Sporttip: Spieler erzielt ein Tor</h3>
              <div class="formatted-text">${formatRichText(json.goal_players)}</div>
            </div>

            <div class="result-section">
              <h3>👟 Sporttip: Spieler Torvorlagen</h3>
              <div class="formatted-text">${formatRichText(json.assist_players)}</div>
            </div>
          </div>
        `;
      } catch (e) {
        card.innerHTML = `
          ${renderModalHero(matchPreview, null)}
          <div class="modal-content-pad"><div class="loader">Verbindungsfehler bei der Analyse. Bitte erneut versuchen.</div></div>
        `;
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
            <div class="formatted-text">${formatRichText(json.result)}</div>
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
            <div class="formatted-text">${formatRichText(json.result)}</div>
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
      alert("✅ Zum Sporttip-Merkzettel hinzugefügt!");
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
        container.innerHTML = '<p style="color:var(--muted); font-size:0.9rem;">Noch keine Tipps gespeichert. Öffne ein Spiel und klicke auf eine Quote oder «+ Schein».</p>';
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
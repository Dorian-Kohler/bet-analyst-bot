import asyncio
from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse, JSONResponse


def create_app(engine) -> FastAPI:
    app = FastAPI(title="Sporttip Match-Center • Schweiz")

    @app.get("/", response_class=HTMLResponse)
    async def index():
        return HTMLResponse(
            content=HTML_PAGE,
            headers={"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0"},
        )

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
            if league and league.lower() not in g["league"].lower():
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
                "home_color": g.get("home_color", "#d52b1e"),
                "away_color": g.get("away_color", "#2563eb"),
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
<html lang="de-CH">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0" />
  <meta name="theme-color" content="#0c1017" />
  <meta name="apple-mobile-web-app-capable" content="yes" />
  <title>Sporttip Match-Center • Schweiz</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
  <style>
    :root {
      --bg: #0c1017;
      --surface: rgba(19, 25, 36, 0.88);
      --surface-solid: #131924;
      --surface-elevated: #1a2232;
      --border: rgba(255, 255, 255, 0.08);
      --border-strong: rgba(255, 255, 255, 0.16);
      --swiss-red: #d52b1e;
      --swiss-red-hover: #b91c1c;
      --alpine-green: #16a34a;
      --alpine-amber: #d97706;
      --text: #f3f5f8;
      --text-secondary: #cbd5e1;
      --muted: #8b98a9;
      --tabular: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    }

    *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }

    body {
      font-family: var(--tabular);
      background-color: var(--bg);
      color: var(--text);
      line-height: 1.5;
      min-height: 100vh;
      padding-bottom: 96px;
      -webkit-font-smoothing: antialiased;
    }

    /* ALPINE HERO BACKDROP (FIXED SUBTLE SWISS MOUNTAINS) */
    .alpine-canvas {
      position: fixed;
      top: 0; left: 0; right: 0;
      height: 440px;
      z-index: 0;
      pointer-events: none;
      overflow: hidden;
    }
    .alpine-photo {
      width: 100%;
      height: 100%;
      object-fit: cover;
      object-position: center 35%;
      opacity: 0.26;
      filter: saturate(0.85) contrast(1.08);
    }
    .alpine-silhouette {
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
      opacity: 0.55;
    }
    .alpine-fade {
      position: absolute;
      inset: 0;
      background: linear-gradient(
        180deg,
        rgba(12, 16, 23, 0.35) 0%,
        rgba(12, 16, 23, 0.72) 58%,
        var(--bg) 100%
      );
    }

    /* HEADER */
    header {
      position: sticky;
      top: 0;
      z-index: 40;
      background: rgba(12, 16, 23, 0.78);
      backdrop-filter: blur(18px);
      -webkit-backdrop-filter: blur(18px);
      border-bottom: 1px solid var(--border);
      padding: 13px 20px;
    }
    .header-inner {
      max-width: 1160px;
      margin: 0 auto;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
    }
    .brand {
      display: flex;
      align-items: center;
      gap: 11px;
      font-weight: 800;
      font-size: 1.08rem;
      letter-spacing: -0.02em;
    }
    .swiss-crest {
      width: 30px;
      height: 30px;
      border-radius: 7px;
      background: var(--swiss-red);
      display: flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
      box-shadow: 0 2px 8px rgba(0, 0, 0, 0.35);
    }
    .brand-sub {
      font-size: 0.72rem;
      font-weight: 600;
      color: var(--muted);
      padding-left: 10px;
      border-left: 1px solid var(--border-strong);
      letter-spacing: 0.02em;
    }
    .live-indicator {
      display: inline-flex;
      align-items: center;
      gap: 7px;
      font-size: 0.76rem;
      font-weight: 600;
      color: var(--text-secondary);
      background: rgba(255, 255, 255, 0.05);
      border: 1px solid var(--border);
      padding: 5px 11px;
      border-radius: 999px;
      white-space: nowrap;
    }
    .live-dot {
      width: 6px;
      height: 6px;
      border-radius: 50%;
      background: #22c55e;
    }

    /* ALPINE WELCOME STRIP */
    .hero-banner {
      position: relative;
      z-index: 2;
      max-width: 1160px;
      margin: 20px auto 0;
      padding: 0 16px;
    }
    .hero-banner-inner {
      display: flex;
      justify-content: space-between;
      align-items: flex-end;
      flex-wrap: wrap;
      gap: 12px;
      padding-bottom: 14px;
      border-bottom: 1px solid var(--border);
    }
    .hero-title {
      font-size: 1.45rem;
      font-weight: 800;
      letter-spacing: -0.025em;
      color: #ffffff;
    }
    .hero-subtitle {
      font-size: 0.84rem;
      color: var(--muted);
      margin-top: 2px;
    }

    /* NAVIGATION TABS */
    .nav-tabs {
      position: relative;
      z-index: 2;
      max-width: 1160px;
      margin: 14px auto 0;
      padding: 0 16px;
      display: flex;
      gap: 6px;
      overflow-x: auto;
      scrollbar-width: none;
    }
    .nav-tabs::-webkit-scrollbar { display: none; }
    .tab-btn {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      background: rgba(19, 25, 36, 0.75);
      color: var(--muted);
      border: 1px solid var(--border);
      padding: 9px 16px;
      border-radius: 10px;
      font-weight: 600;
      font-size: 0.86rem;
      cursor: pointer;
      white-space: nowrap;
      transition: all 0.15s ease;
    }
    .tab-btn:hover {
      color: var(--text);
      background: var(--surface-elevated);
    }
    .tab-btn.active {
      background: #f8fafc;
      color: #0c1017;
      border-color: #f8fafc;
      font-weight: 700;
    }
    .tab-count {
      background: rgba(213, 43, 30, 0.18);
      color: #fca5a5;
      padding: 1px 7px;
      border-radius: 999px;
      font-size: 0.74rem;
      font-weight: 700;
    }
    .tab-btn.active .tab-count {
      background: var(--swiss-red);
      color: #fff;
    }

    main {
      position: relative;
      z-index: 2;
      max-width: 1160px;
      margin: 16px auto;
      padding: 0 16px;
    }
    .panel { display: none; animation: fadeIn 0.18s ease; }
    .panel.active { display: block; }
    @keyframes fadeIn { from { opacity: 0; transform: translateY(4px); } to { opacity: 1; transform: translateY(0); } }

    /* QUICK LEAGUE PILLS */
    .quick-pills {
      display: flex;
      gap: 6px;
      overflow-x: auto;
      padding-bottom: 12px;
      scrollbar-width: none;
    }
    .quick-pills::-webkit-scrollbar { display: none; }
    .q-pill {
      background: rgba(19, 25, 36, 0.82);
      border: 1px solid var(--border);
      color: var(--text-secondary);
      padding: 6px 13px;
      border-radius: 8px;
      font-size: 0.79rem;
      font-weight: 600;
      cursor: pointer;
      white-space: nowrap;
      transition: all 0.14s ease;
    }
    .q-pill:hover {
      border-color: var(--border-strong);
      color: #fff;
    }
    .q-pill.active {
      background: rgba(213, 43, 30, 0.16);
      border-color: rgba(213, 43, 30, 0.55);
      color: #ffffff;
    }

    /* FILTER BAR */
    .filter-bar {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(195px, 1fr));
      gap: 12px;
      background: var(--surface);
      backdrop-filter: blur(14px);
      padding: 15px;
      border-radius: 14px;
      border: 1px solid var(--border);
      margin-bottom: 18px;
    }
    label {
      display: block;
      font-size: 0.71rem;
      color: var(--muted);
      margin-bottom: 5px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.05em;
    }
    select, input[type="text"], input[type="number"] {
      width: 100%;
      background: #090d13;
      color: var(--text);
      border: 1px solid var(--border);
      padding: 10px 12px;
      border-radius: 9px;
      font-family: inherit;
      font-size: 0.9rem;
      outline: none;
      transition: border-color 0.15s;
    }
    select:focus, input:focus { border-color: rgba(255, 255, 255, 0.35); }

    .btn {
      background: var(--swiss-red);
      color: #fff;
      border: none;
      padding: 10px 16px;
      border-radius: 9px;
      font-family: inherit;
      font-weight: 600;
      font-size: 0.87rem;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 7px;
      transition: background 0.15s ease, transform 0.1s ease;
    }
    .btn:hover { background: var(--swiss-red-hover); }
    .btn:active { transform: scale(0.99); }
    .btn-secondary {
      background: var(--surface-elevated);
      border: 1px solid var(--border-strong);
      color: var(--text);
    }
    .btn-secondary:hover { background: #232e42; }
    .btn-sm { padding: 8px 12px; font-size: 0.81rem; border-radius: 8px; }

    /* MATCH CARDS GRID */
    .matches-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
      gap: 13px;
    }
    .match-card {
      position: relative;
      overflow: hidden;
      background: var(--surface);
      backdrop-filter: blur(12px);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 16px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      gap: 13px;
      cursor: pointer;
      transition: transform 0.15s ease, border-color 0.15s ease, background 0.15s ease;
    }
    .match-card::before {
      content: "";
      position: absolute;
      top: 0; left: 0; bottom: 0;
      width: 3px;
      background: linear-gradient(180deg, var(--club-home, #d52b1e), var(--club-away, #334155));
      opacity: 0.85;
    }
    .match-card:hover {
      transform: translateY(-2px);
      border-color: var(--border-strong);
      background: rgba(24, 32, 46, 0.94);
    }
    .match-meta {
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 0.74rem;
      color: var(--muted);
      gap: 8px;
    }
    .league-tag {
      font-weight: 600;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .kickoff-badge {
      font-variant-numeric: tabular-nums;
      background: rgba(255, 255, 255, 0.06);
      color: var(--text);
      padding: 3px 8px;
      border-radius: 6px;
      font-weight: 600;
      white-space: nowrap;
    }
    .teams-showcase {
      display: flex;
      flex-direction: column;
      gap: 10px;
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
      gap: 11px;
      min-width: 0;
    }
    .team-crest {
      width: 30px;
      height: 30px;
      object-fit: contain;
      flex-shrink: 0;
    }
    .crest-fallback {
      width: 30px;
      height: 30px;
      border-radius: 50%;
      background: rgba(255, 255, 255, 0.06);
      border: 1px solid var(--border-strong);
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 0.72rem;
      font-weight: 700;
      color: var(--text-secondary);
      flex-shrink: 0;
    }
    .team-name {
      font-size: 0.98rem;
      font-weight: 700;
      letter-spacing: -0.01em;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .team-rec {
      font-variant-numeric: tabular-nums;
      font-size: 0.73rem;
      color: var(--muted);
      background: rgba(255, 255, 255, 0.04);
      padding: 2px 7px;
      border-radius: 5px;
      flex-shrink: 0;
    }
    .card-footer {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      padding-top: 10px;
      border-top: 1px solid var(--border);
    }
    .stadium-line {
      font-size: 0.75rem;
      color: var(--muted);
      display: flex;
      align-items: center;
      gap: 5px;
      min-width: 0;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .open-link {
      font-size: 0.78rem;
      font-weight: 700;
      color: #f8fafc;
      display: inline-flex;
      align-items: center;
      gap: 4px;
      white-space: nowrap;
      flex-shrink: 0;
    }

    /* FULL-SCREEN MATCH-CENTER MODAL */
    .modal-overlay {
      display: none;
      position: fixed;
      inset: 0;
      background: #080b10;
      z-index: 100;
      overflow-y: auto;
    }
    .modal-overlay.open { display: block; }

    .fullscreen-stadium-backdrop {
      position: fixed;
      inset: 0;
      z-index: 0;
      pointer-events: none;
      overflow: hidden;
    }
    .fullscreen-stadium-backdrop img {
      width: 100%;
      height: 100%;
      object-fit: cover;
      object-position: center;
      filter: brightness(0.28) blur(14px) saturate(1.1);
      transform: scale(1.06);
    }
    .fullscreen-stadium-tint {
      position: absolute;
      inset: 0;
      background: linear-gradient(180deg, rgba(12, 16, 23, 0.42) 0%, rgba(12, 16, 23, 0.94) 65%, #0c1017 100%);
    }

    .match-center-shell {
      position: relative;
      z-index: 2;
      max-width: 900px;
      margin: 18px auto 56px;
      padding: 0 14px;
    }

    .stadium-stage {
      position: relative;
      border-radius: 18px;
      overflow: hidden;
      border: 1px solid var(--border-strong);
      background: #101622;
      box-shadow: 0 20px 50px rgba(0, 0, 0, 0.55);
    }
    .stadium-panorama {
      position: relative;
      height: 235px;
      width: 100%;
      overflow: hidden;
    }
    .stadium-panorama img {
      width: 100%;
      height: 100%;
      object-fit: cover;
      object-position: center;
      filter: brightness(0.82) contrast(1.04);
    }
    .stadium-panorama-fade {
      position: absolute;
      inset: 0;
      background: linear-gradient(180deg, rgba(12, 16, 23, 0.35) 0%, rgba(12, 16, 23, 0.12) 45%, rgba(16, 22, 34, 0.98) 100%);
    }
    .stage-top-controls {
      position: absolute;
      top: 14px;
      left: 16px;
      right: 16px;
      z-index: 3;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      flex-wrap: wrap;
    }
    .stadium-badge {
      display: inline-flex;
      align-items: center;
      gap: 7px;
      background: rgba(12, 16, 23, 0.78);
      backdrop-filter: blur(12px);
      -webkit-backdrop-filter: blur(12px);
      border: 1px solid rgba(255, 255, 255, 0.16);
      color: #f8fafc;
      font-size: 0.78rem;
      font-weight: 600;
      padding: 6px 13px;
      border-radius: 8px;
    }

    .broadcast-header {
      position: relative;
      z-index: 3;
      margin-top: -52px;
      padding: 0 18px 18px;
    }
    .matchup-glass {
      background: rgba(18, 24, 36, 0.88);
      backdrop-filter: blur(18px);
      -webkit-backdrop-filter: blur(18px);
      border: 1px solid var(--border-strong);
      border-radius: 15px;
      padding: 18px 16px;
      display: grid;
      grid-template-columns: 1fr auto 1fr;
      align-items: center;
      gap: 14px;
      text-align: center;
    }
    .b-team {
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 8px;
    }
    .crest-halo {
      width: 72px;
      height: 72px;
      border-radius: 16px;
      background: rgba(255, 255, 255, 0.04);
      border: 1px solid var(--border-strong);
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 10px;
    }
    .crest-halo img {
      width: 100%;
      height: 100%;
      object-fit: contain;
    }
    .crest-halo-initials {
      font-size: 1.25rem;
      font-weight: 800;
      color: var(--text);
    }
    .b-team-name {
      font-size: 1.08rem;
      font-weight: 800;
      letter-spacing: -0.015em;
    }
    .b-team-role {
      font-size: 0.69rem;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: var(--muted);
      font-weight: 600;
    }
    .b-center {
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 5px;
    }
    .vs-pill {
      background: rgba(255, 255, 255, 0.08);
      border: 1px solid var(--border-strong);
      color: #fff;
      padding: 4px 12px;
      border-radius: 6px;
      font-size: 0.74rem;
      font-weight: 800;
      letter-spacing: 0.1em;
    }
    .b-kickoff {
      font-variant-numeric: tabular-nums;
      font-size: 0.84rem;
      font-weight: 700;
      color: #f8fafc;
    }
    .b-league {
      font-size: 0.72rem;
      color: var(--muted);
    }

    /* INNER SUB-TABS */
    .sub-tabs {
      display: flex;
      gap: 6px;
      margin-top: 14px;
      overflow-x: auto;
      scrollbar-width: none;
    }
    .sub-tabs::-webkit-scrollbar { display: none; }
    .sub-tab-btn {
      flex: 1;
      background: rgba(19, 25, 36, 0.85);
      border: 1px solid var(--border);
      color: var(--muted);
      padding: 10px 14px;
      border-radius: 10px;
      font-size: 0.83rem;
      font-weight: 600;
      cursor: pointer;
      white-space: nowrap;
      transition: all 0.14s ease;
    }
    .sub-tab-btn:hover { color: var(--text); }
    .sub-tab-btn.active {
      background: #f8fafc;
      color: #0c1017;
      border-color: #f8fafc;
      font-weight: 700;
    }
    .sub-panel { display: none; margin-top: 12px; }
    .sub-panel.active { display: block; animation: fadeIn 0.16s ease; }

    /* CLICKABLE ODDS STRIP */
    .odds-strip {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
      gap: 8px;
      margin-top: 14px;
    }
    .odd-btn {
      background: rgba(16, 22, 34, 0.9);
      border: 1px solid var(--border-strong);
      border-radius: 10px;
      padding: 9px 11px;
      color: var(--text);
      cursor: pointer;
      text-align: center;
      transition: all 0.14s ease;
    }
    .odd-btn:hover {
      border-color: var(--alpine-green);
      background: rgba(22, 163, 74, 0.12);
    }
    .odd-btn span {
      display: block;
      font-size: 0.71rem;
      color: var(--muted);
      margin-bottom: 2px;
    }
    .odd-btn strong {
      font-variant-numeric: tabular-nums;
      font-size: 1rem;
      color: #ffffff;
    }

    /* CONTENT SECTIONS */
    .result-box {
      background: var(--surface);
      backdrop-filter: blur(14px);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 20px;
      margin-top: 16px;
    }
    .glass-section {
      background: rgba(16, 22, 34, 0.9);
      backdrop-filter: blur(14px);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 18px;
      margin-bottom: 12px;
    }
    .glass-section h3 {
      font-size: 0.94rem;
      font-weight: 700;
      color: #f8fafc;
      margin-bottom: 11px;
      padding-bottom: 8px;
      border-bottom: 1px solid var(--border);
    }
    .formatted-text {
      font-size: 0.91rem;
      color: var(--text-secondary);
      line-height: 1.65;
    }
    .formatted-text p { margin-bottom: 9px; }
    .formatted-text p:last-child { margin-bottom: 0; }
    .formatted-text strong { color: #ffffff; }

    .badge-safe {
      background: rgba(22, 163, 74, 0.16);
      color: #86efac;
      border: 1px solid rgba(22, 163, 74, 0.35);
      padding: 1px 7px;
      border-radius: 5px;
      font-size: 0.78rem;
      font-weight: 600;
    }
    .badge-mid {
      background: rgba(217, 119, 6, 0.16);
      color: #fcd34d;
      border: 1px solid rgba(217, 119, 6, 0.35);
      padding: 1px 7px;
      border-radius: 5px;
      font-size: 0.78rem;
      font-weight: 600;
    }
    .badge-risk {
      background: rgba(213, 43, 30, 0.16);
      color: #fca5a5;
      border: 1px solid rgba(213, 43, 30, 0.35);
      padding: 1px 7px;
      border-radius: 5px;
      font-size: 0.78rem;
      font-weight: 600;
    }

    .bet-pick-card {
      background: rgba(12, 16, 23, 0.85);
      border: 1px solid var(--border-strong);
      border-left: 3px solid var(--alpine-green);
      border-radius: 11px;
      padding: 13px 15px;
      margin-bottom: 10px;
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 12px;
    }
    .bet-pick-card:last-child { margin-bottom: 0; }

    .loader {
      text-align: center;
      padding: 36px 16px;
      color: var(--muted);
      font-size: 0.9rem;
      font-weight: 500;
    }
    .checkbox-row {
      display: flex;
      align-items: center;
      gap: 8px;
      padding-top: 23px;
      font-size: 0.86rem;
      color: var(--text-secondary);
      cursor: pointer;
    }
    .slip-item {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      background: #090d13;
      border: 1px solid var(--border);
      padding: 12px 14px;
      border-radius: 10px;
      margin-bottom: 8px;
    }

    /* SUBTLE TOAST NOTIFICATION */
    .toast {
      position: fixed;
      bottom: 20px;
      right: 20px;
      z-index: 200;
      background: #182030;
      color: #ffffff;
      border: 1px solid var(--border-strong);
      border-left: 3px solid var(--alpine-green);
      padding: 11px 16px;
      border-radius: 10px;
      font-size: 0.85rem;
      font-weight: 600;
      box-shadow: 0 12px 30px rgba(0, 0, 0, 0.5);
      opacity: 0;
      transform: translateY(10px);
      pointer-events: none;
      transition: all 0.2s ease;
    }
    .toast.show {
      opacity: 1;
      transform: translateY(0);
    }

    @media (max-width: 600px) {
      .stadium-panorama { height: 185px; }
      .broadcast-header { margin-top: -40px; padding: 0 12px 14px; }
      .crest-halo { width: 56px; height: 56px; padding: 8px; border-radius: 12px; }
      .b-team-name { font-size: 0.93rem; }
      .matchup-glass { padding: 14px 10px; gap: 8px; }
      .hero-title { font-size: 1.22rem; }
    }
  </style>
</head>
<body>
  <!-- SWISS ALPS ATMOSPHERIC BACKDROP -->
  <div class="alpine-canvas">
    <img
      class="alpine-photo"
      src="https://upload.wikimedia.org/wikipedia/commons/thumb/6/60/Matterhorn_from_Domh%C3%BCtte_-_2.jpg/1600px-Matterhorn_from_Domh%C3%BCtte_-_2.jpg"
      alt="Schweizer Alpen"
      onerror="this.style.display='none'"
    />
    <svg class="alpine-silhouette" viewBox="0 0 1440 440" preserveAspectRatio="none">
      <polygon points="0,330 160,210 310,275 490,145 670,260 860,120 1050,245 1240,165 1440,255 1440,440 0,440" fill="#111826" fill-opacity="0.72" />
      <polygon points="0,375 210,270 390,320 580,215 790,310 980,205 1190,295 1440,235 1440,440 0,440" fill="#0c1017" fill-opacity="0.92" />
    </svg>
    <div class="alpine-fade"></div>
  </div>

  <header>
    <div class="header-inner">
      <div class="brand">
        <div class="swiss-crest" aria-label="Schweiz">
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
            <rect x="6.5" y="2.5" width="3" height="11" rx="0.5" fill="#ffffff"/>
            <rect x="2.5" y="6.5" width="11" height="3" rx="0.5" fill="#ffffff"/>
          </svg>
        </div>
        <span>Sporttip Match-Center</span>
        <span class="brand-sub">Schweiz • Analyse</span>
      </div>
      <div class="live-indicator"><span class="live-dot"></span> Live-Quoten</div>
    </div>
  </header>

  <div class="hero-banner">
    <div class="hero-banner-inner">
      <div>
        <h1 class="hero-title">Spielplan &amp; Wettmarkt-Analyse</h1>
        <p class="hero-subtitle">Bevorstehende Männer-Profi-Spiele mit Sporttip-Märkten, Quotenvergleich und Kader-Check</p>
      </div>
    </div>
  </div>

  <nav class="nav-tabs">
    <button class="tab-btn active" onclick="switchTab('spiele', this)">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><path d="M12 6l3 4-1.5 4.5h-3L9 10z"/></svg>
      Spiele &amp; Stadien
    </button>
    <button class="tab-btn" onclick="switchTab('kombi', this)">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 8h10M7 12h10M7 16h6"/></svg>
      Kombi-Generator
    </button>
    <button class="tab-btn" onclick="switchTab('value', this)">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="22 7 13.5 15.5 8.5 10.5 2 17"/><polyline points="16 7 22 7 22 13"/></svg>
      Quoten-Value
    </button>
    <button class="tab-btn" onclick="switchTab('merkzettel', this)">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 5H7a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-2"/><rect x="9" y="3" width="6" height="4" rx="1"/></svg>
      Merkzettel <span class="tab-count" id="slipCount">0</span>
    </button>
  </nav>

  <main>
    <!-- TAB 1: SPIELE & ANALYSE -->
    <section id="tab-spiele" class="panel active">
      <div class="quick-pills" id="quickPills">
        <button class="q-pill active" onclick="setQuickLeague('', this)">Alle Wettbewerbe</button>
        <button class="q-pill" onclick="setQuickLeague('Super League', this)">Super League (CH)</button>
        <button class="q-pill" onclick="setQuickLeague('Champions League', this)">Champions League</button>
        <button class="q-pill" onclick="setQuickLeague('Europa League', this)">Europa League</button>
        <button class="q-pill" onclick="setQuickLeague('Conference League', this)">Conference League</button>
        <button class="q-pill" onclick="setQuickLeague('Bundesliga', this)">Bundesliga</button>
        <button class="q-pill" onclick="setQuickLeague('Premier League', this)">Premier League</button>
        <button class="q-pill" onclick="setQuickLeague('La Liga', this)">La Liga</button>
        <button class="q-pill" onclick="setQuickLeague('Serie A', this)">Serie A</button>
      </div>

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
          <button class="btn" style="width:100%;" onclick="loadMatches()">Aktualisieren</button>
        </div>
      </div>

      <div id="matchesContainer" class="matches-grid">
        <div class="loader">Lade bevorstehende Spiele...</div>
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
          <input type="text" id="kombiLeague" placeholder="z. B. Champions League, Super League" />
        </div>
        <div>
          <label>Anstosszeit (optional)</label>
          <input type="text" id="kombiTime" placeholder="z. B. 21 uhr, 18:45, ab 20 uhr" />
        </div>
        <label class="checkbox-row">
          <input type="checkbox" id="kombiGoalsOnly" />
          Nur Tor-Märkte (Over/Under, BTTS)
        </label>
      </div>
      <button class="btn" onclick="generateKombi()">Sporttip-Kombi erstellen</button>
      <div id="kombiResult"></div>
    </section>

    <!-- TAB 3: SHARP-MONEY VALUE -->
    <section id="tab-value" class="panel">
      <div class="result-box" style="margin-top:0;">
        <h2 style="font-size:1.08rem; margin-bottom:6px;">Quotenvergleich &amp; Sharp-Money-Scanner</h2>
        <p style="color:var(--muted); font-size:0.87rem; margin-bottom:14px;">
          Vergleicht scharfe Profi-Buchmacher (Pinnacle) mit dem Gesamtmarkt und zeigt Partien mit deutlicher Quotenabweichung.
        </p>
        <button class="btn" onclick="runValueScanner()">Nach Value-Quoten suchen</button>
        <div id="valueResult"></div>
      </div>
    </section>

    <!-- TAB 4: MERKZETTEL -->
    <section id="tab-merkzettel" class="panel">
      <div class="result-box" style="margin-top:0;">
        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; margin-bottom:14px;">
          <h2 style="font-size:1.08rem;">Persönlicher Sporttip-Merkzettel</h2>
          <button class="btn btn-secondary btn-sm" onclick="clearSlip()">Alle entfernen</button>
        </div>
        <div id="slipItems"></div>
        <div style="display:grid; grid-template-columns: 1fr 1fr; gap:12px; margin-top:14px; padding-top:14px; border-top:1px solid var(--border);">
          <div>
            <label>Einsatz (CHF)</label>
            <input type="number" id="stakeInput" value="20" min="1" oninput="renderSlip()" />
          </div>
          <div style="display:flex; flex-direction:column; justify-content:center;">
            <span style="font-size:0.78rem; color:var(--muted);">Möglicher Gewinn (CHF)</span>
            <strong id="payoutDisplay" style="font-variant-numeric:tabular-nums; font-size:1.22rem; color:#4ade80;">0.00 CHF</strong>
          </div>
        </div>
      </div>
    </section>
  </main>

  <!-- FULLSCREEN STADIUM MATCH-CENTER OVERLAY -->
  <div id="analyseModal" class="modal-overlay">
    <div class="fullscreen-stadium-backdrop" id="fullscreenBackdrop">
      <img id="backdropImg" src="" alt="" />
      <div class="fullscreen-stadium-tint"></div>
    </div>
    <div class="match-center-shell" id="modalCard"></div>
  </div>

  <!-- TOAST NOTIFICATION -->
  <div id="toast" class="toast">Zum Merkzettel hinzugefügt</div>

  <script>
    let searchTimer = null;
    let toastTimer = null;
    let betSlip = JSON.parse(localStorage.getItem("sporttip_slip") || "[]");

    // Schweizer Alpen-Panorama bei Dämmerung als ruhiger Fallback ohne Stadionfoto
    const DEFAULT_STADIUM_SVG = "data:image/svg+xml;utf8," + encodeURIComponent(`
      <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1440 520">
        <defs>
          <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#172033"/>
            <stop offset="55%" stop-color="#101724"/>
            <stop offset="100%" stop-color="#0c1017"/>
          </linearGradient>
          <linearGradient id="snow" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#e2e8f0" stop-opacity="0.24"/>
            <stop offset="100%" stop-color="#1e293b" stop-opacity="0.05"/>
          </linearGradient>
        </defs>
        <rect width="1440" height="520" fill="url(#sky)"/>
        <polygon points="0,380 180,220 340,295 540,120 740,275 940,105 1140,255 1310,175 1440,265 1440,520 0,520" fill="#162032"/>
        <polygon points="540,120 605,172 562,186 525,165 495,180" fill="url(#snow)"/>
        <polygon points="940,105 1012,162 965,176 922,155 885,172" fill="url(#snow)"/>
        <polygon points="0,425 240,290 450,350 660,235 880,340 1110,225 1330,320 1440,280 1440,520 0,520" fill="#0f1520"/>
      </svg>
    `);

    function showToast(msg) {
      const el = document.getElementById("toast");
      el.textContent = msg;
      el.classList.add("show");
      clearTimeout(toastTimer);
      toastTimer = setTimeout(() => el.classList.remove("show"), 2400);
    }

    function switchTab(tabId, btnEl) {
      document.querySelectorAll(".panel").forEach(p => p.classList.remove("active"));
      document.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
      document.getElementById("tab-" + tabId).classList.add("active");
      btnEl.classList.add("active");
      if (tabId === "merkzettel") renderSlip();
    }

    function switchSubTab(subId, btnEl) {
      document.querySelectorAll(".sub-panel").forEach(p => p.classList.remove("active"));
      document.querySelectorAll(".sub-tab-btn").forEach(b => b.classList.remove("active"));
      document.getElementById("sub-" + subId).classList.add("active");
      btnEl.classList.add("active");
    }

    function setQuickLeague(leaguePart, btnEl) {
      document.querySelectorAll(".q-pill").forEach(p => p.classList.remove("active"));
      btnEl.classList.add("active");
      const sel = document.getElementById("leagueSelect");
      if (!leaguePart) {
        sel.value = "";
      } else {
        let matchedVal = "";
        for (const opt of sel.options) {
          if (opt.value.toLowerCase().includes(leaguePart.toLowerCase())) {
            matchedVal = opt.value;
            break;
          }
        }
        sel.value = matchedVal || leaguePart;
      }
      loadMatches();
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
          .replace(/🟢 Eher sicher/g, '<span class="badge-safe">Hohe Wahrscheinlichkeit</span>')
          .replace(/🟡 Mittel/g, '<span class="badge-mid">Mittleres Risiko</span>')
          .replace(/🔴 Eher unsicher/g, '<span class="badge-risk">Erhöhtes Risiko</span>');
        return `<p>${html}</p>`;
      }).join("");
    }

    function getInitials(teamName) {
      return escapeHtml((teamName || "?").replace(/^FC\s+|^BSC\s+|^AS\s+|^AC\s+|^Al-/i, "").slice(0, 2).toUpperCase());
    }

    function renderSmallCrest(logoUrl, teamName) {
      const ini = getInitials(teamName);
      if (!logoUrl) return `<div class="crest-fallback">${ini}</div>`;
      return `<img class="team-crest" src="${escapeHtml(logoUrl)}" alt="" onerror="this.outerHTML='<div class=\\'crest-fallback\\'>${ini}</div>'" />`;
    }

    function renderHaloCrest(logoUrl, teamName) {
      const ini = getInitials(teamName);
      const inner = logoUrl
        ? `<img src="${escapeHtml(logoUrl)}" alt="" onerror="this.outerHTML='<span class=\\'crest-halo-initials\\'>${ini}</span>'" />`
        : `<span class="crest-halo-initials">${ini}</span>`;
      return `<div class="crest-halo">${inner}</div>`;
    }

    async function loadMatches() {
      const days = document.getElementById("daySelect").value;
      const leagueSelect = document.getElementById("leagueSelect");
      const currentLeague = leagueSelect.value;
      const q = document.getElementById("teamSearch").value.trim();
      const container = document.getElementById("matchesContainer");
      container.innerHTML = '<div class="loader">Lade bevorstehende Partien...</div>';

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
          container.innerHTML = '<div class="loader">Keine bevorstehenden Partien für diesen Filter gefunden.</div>';
          return;
        }

        container.innerHTML = "";
        json.matches.forEach(m => {
          const card = document.createElement("div");
          card.className = "match-card";
          card.style.setProperty("--club-home", m.home_color || "#d52b1e");
          card.style.setProperty("--club-away", m.away_color || "#334155");

          const stadiumLabel = m.venue_name
            ? `${escapeHtml(m.venue_name)}${m.venue_city ? " · " + escapeHtml(m.venue_city) : ""}`
            : `Heimspiel ${escapeHtml(m.home_team)}`;

          card.innerHTML = `
            <div>
              <div class="match-meta">
                <span class="league-tag">${escapeHtml(m.league)}</span>
                <span class="kickoff-badge">${escapeHtml(m.kickoff)}</span>
              </div>
              <div class="teams-showcase" style="margin-top:12px;">
                <div class="team-row">
                  <div class="team-left">
                    ${renderSmallCrest(m.home_logo, m.home_team)}
                    <span class="team-name">${escapeHtml(m.home_team)}</span>
                  </div>
                  ${m.home_record ? `<span class="team-rec">${escapeHtml(m.home_record)}</span>` : ""}
                </div>
                <div class="team-row">
                  <div class="team-left">
                    ${renderSmallCrest(m.away_logo, m.away_team)}
                    <span class="team-name">${escapeHtml(m.away_team)}</span>
                  </div>
                  ${m.away_record ? `<span class="team-rec">${escapeHtml(m.away_record)}</span>` : ""}
                </div>
              </div>
            </div>
            <div class="card-footer">
              <div class="stadium-line">
                <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="flex-shrink:0;"><path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/></svg>
                <span>${stadiumLabel}</span>
              </div>
              <span class="open-link">Analyse &rarr;</span>
            </div>
          `;
          card.addEventListener("click", () => openAnalyse(m));
          container.appendChild(card);
        });
      } catch (err) {
        container.innerHTML = '<div class="loader">Fehler beim Laden der Spiele. Bitte kurz neu laden.</div>';
      }
    }

    function setFullscreenStadium(bgUrl) {
      const img = document.getElementById("backdropImg");
      img.src = bgUrl || DEFAULT_STADIUM_SVG;
      img.onerror = () => { img.src = DEFAULT_STADIUM_SVG; };
    }

    function buildStadiumStageHtml(info, stadiumObj = null) {
      const st = stadiumObj || {};
      const stName = st.name || info.venue_name || `Heimstadion ${info.home_team}`;
      const stCity = st.city || info.venue_city || "";
      const stCap = st.capacity ? ` · ${Number(st.capacity).toLocaleString("de-CH")} Plätze` : "";
      const bgUrl = st.image_url || DEFAULT_STADIUM_SVG;

      setFullscreenStadium(bgUrl);

      return `
        <div class="stadium-stage">
          <div class="stadium-panorama">
            <img src="${escapeHtml(bgUrl)}" alt="Stadion" onerror="this.src='${DEFAULT_STADIUM_SVG}'" />
            <div class="stadium-panorama-fade"></div>
            <div class="stage-top-controls">
              <div class="stadium-badge">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/></svg>
                <span>${escapeHtml(stName)}${stCity ? " · " + escapeHtml(stCity) : ""}${escapeHtml(stCap)}</span>
              </div>
              <button class="btn btn-secondary btn-sm" onclick="closeModal()">Schliessen</button>
            </div>
          </div>

          <div class="broadcast-header">
            <div class="matchup-glass">
              <div class="b-team">
                ${renderHaloCrest(info.home_logo, info.home_team)}
                <div class="b-team-name">${escapeHtml(info.home_team)}</div>
                <div class="b-team-role">Heim</div>
              </div>
              <div class="b-center">
                <div class="vs-pill">VS</div>
                <div class="b-kickoff">${escapeHtml(info.kickoff || "")}</div>
                <div class="b-league">${escapeHtml(info.league || "")}</div>
              </div>
              <div class="b-team">
                ${renderHaloCrest(info.away_logo, info.away_team)}
                <div class="b-team-name">${escapeHtml(info.away_team)}</div>
                <div class="b-team-role">Auswärts</div>
              </div>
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
      return blocks.map(blk => {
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
        ${buildStadiumStageHtml(matchPreview, null)}
        <div class="glass-section" style="margin-top:14px;">
          <div class="loader">Lade Stadion-Details, Live-Quoten und Spielanalyse...</div>
        </div>
      `;
      modal.classList.add("open");
      document.body.style.overflow = "hidden";

      try {
        const res = await fetch(`/api/analyse?team=${encodeURIComponent(matchPreview.raw_home)}`);
        const json = await res.json();
        if (json.error) {
          card.innerHTML = `
            ${buildStadiumStageHtml(matchPreview, null)}
            <div class="glass-section" style="margin-top:14px;"><div class="loader">${escapeHtml(json.error)}</div></div>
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
              <span>1 · ${escapeHtml(d.home_team)}</span>
              <strong>${odds["1"]}</strong>
            </button>
            <button class="odd-btn" onclick="addToSlip('${mEsc}', 'Endergebnis: Unentschieden (X)', ${odds['X']})">
              <span>X · Remis</span>
              <strong>${odds["X"]}</strong>
            </button>
            <button class="odd-btn" onclick="addToSlip('${mEsc}', 'Endergebnis: Sieg ${escapeHtml(d.away_team).replace(/'/g, "\\'")}', ${odds['2']})">
              <span>2 · ${escapeHtml(d.away_team)}</span>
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
          ${buildStadiumStageHtml(d, d.stadium)}

          ${oddsHtml ? `<div class="odds-strip">${oddsHtml}</div>` : ""}

          <div class="sub-tabs">
            <button class="sub-tab-btn active" onclick="switchSubTab('kritik', this)">Spiel- &amp; Quoten-Analyse</button>
            <button class="sub-tab-btn" onclick="switchSubTab('maerkte', this)">Sporttip-Märkte (Top 3)</button>
            <button class="sub-tab-btn" onclick="switchSubTab('spieler', this)">Torschützen &amp; Vorlagen</button>
          </div>

          <div id="sub-kritik" class="sub-panel active">
            <div class="glass-section">
              <h3>Team-Form &amp; Quoten-Bewertung</h3>
              <div class="formatted-text">${formatRichText(json.analysis)}</div>
            </div>
          </div>

          <div id="sub-maerkte" class="sub-panel">
            <div class="glass-section">
              <h3>Empfohlene Sporttip-Märkte (Klicken für Merkzettel)</h3>
              ${parseBetCards(json.bets, d.match)}
            </div>
          </div>

          <div id="sub-spieler" class="sub-panel">
            <div class="glass-section">
              <h3>Sporttip-Markt: Spieler erzielt ein Tor</h3>
              <div class="formatted-text">${formatRichText(json.goal_players)}</div>
            </div>
            <div class="glass-section">
              <h3>Sporttip-Markt: Spieler Torvorlagen</h3>
              <div class="formatted-text">${formatRichText(json.assist_players)}</div>
            </div>
          </div>
        `;
      } catch (e) {
        card.innerHTML = `
          ${buildStadiumStageHtml(matchPreview, null)}
          <div class="glass-section" style="margin-top:14px;"><div class="loader">Verbindungsfehler bei der Analyse. Bitte erneut versuchen.</div></div>
        `;
      }
    }

    function closeModal() {
      document.getElementById("analyseModal").classList.remove("open");
      document.body.style.overflow = "";
    }

    async function generateKombi() {
      const count = document.getElementById("kombiCount").value;
      const league = document.getElementById("kombiLeague").value;
      const timeStr = document.getElementById("kombiTime").value;
      const goalsOnly = document.getElementById("kombiGoalsOnly").checked;
      const box = document.getElementById("kombiResult");
      box.innerHTML = '<div class="loader">Erstelle Sporttip-Kombiwette...</div>';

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
      box.innerHTML = '<div class="loader">Vergleiche Pinnacle-Quoten mit dem Gesamtmarkt...</div>';
      try {
        const res = await fetch("/api/value");
        const json = await res.json();
        box.innerHTML = `
          <div class="glass-section" style="margin-top:14px;">
            <div class="formatted-text">${formatRichText(json.result)}</div>
          </div>
        `;
      } catch (e) {
        box.innerHTML = '<div class="loader">Fehler beim Quotenvergleich.</div>';
      }
    }

    function updateSlipBadge() {
      document.getElementById("slipCount").textContent = betSlip.length;
    }

    function addToSlip(match, pick, odd) {
      betSlip.push({ match, pick, odd: Number(odd) || 1.80 });
      localStorage.setItem("sporttip_slip", JSON.stringify(betSlip));
      updateSlipBadge();
      showToast("Auf dem Merkzettel gespeichert");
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
        container.innerHTML = '<p style="color:var(--muted); font-size:0.89rem;">Noch keine Tipps gespeichert. Öffne eine Partie und klicke auf eine Quote oder «+ Schein».</p>';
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
            <div style="font-size:0.84rem; color:var(--muted);">${escapeHtml(item.pick)}</div>
          </div>
          <div style="display:flex; align-items:center; gap:8px;">
            <input type="number" step="0.05" value="${item.odd}" style="width:76px;" onchange="updateOdd(${idx}, this.value)" />
            <button class="btn btn-secondary btn-sm" onclick="removeFromSlip(${idx})">Entfernen</button>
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
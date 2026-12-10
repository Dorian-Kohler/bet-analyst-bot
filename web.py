import asyncio
from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse, JSONResponse


def create_app(engine) -> FastAPI:
    app = FastAPI(title="Sporttip Match-Center v3")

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
  <meta name="theme-color" content="#060911" />
  <meta name="apple-mobile-web-app-capable" content="yes" />
  <title>Sporttip Match-Center v3 • Profi-Kritiker</title>
  <style>
    :root {
      --bg: #060911;
      --surface: rgba(14, 21, 35, 0.86);
      --surface-solid: #0e1523;
      --surface-2: rgba(23, 34, 54, 0.9);
      --border: rgba(148, 163, 184, 0.14);
      --border-strong: rgba(148, 163, 184, 0.28);
      --accent: #e11d48;
      --accent-glow: rgba(225, 29, 72, 0.35);
      --green: #10b981;
      --gold: #f59e0b;
      --text: #f8fafc;
      --muted: #94a3b8;
    }
    *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
      background:
        radial-gradient(ellipse at 50% -10%, rgba(225, 29, 72, 0.14), transparent 55%),
        radial-gradient(ellipse at 85% 15%, rgba(59, 130, 246, 0.12), transparent 50%),
        var(--bg);
      color: var(--text);
      line-height: 1.52;
      min-height: 100vh;
      padding-bottom: 90px;
    }

    /* TOP NAVBAR */
    header {
      background: rgba(6, 9, 17, 0.82);
      backdrop-filter: blur(18px);
      -webkit-backdrop-filter: blur(18px);
      border-bottom: 1px solid var(--border);
      padding: 13px 20px;
      position: sticky;
      top: 0;
      z-index: 40;
    }
    .header-inner {
      max-width: 1140px;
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
    .brand-icon {
      width: 34px;
      height: 34px;
      border-radius: 10px;
      background: linear-gradient(135deg, #e11d48, #9f1239);
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 1.1rem;
      box-shadow: 0 4px 16px var(--accent-glow);
    }
    .brand-badge {
      background: rgba(225, 29, 72, 0.18);
      color: #fda4af;
      border: 1px solid rgba(225, 29, 72, 0.38);
      font-size: 0.7rem;
      padding: 2px 8px;
      border-radius: 6px;
      text-transform: uppercase;
      letter-spacing: 0.05em;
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

    /* MAIN NAVIGATION */
    .nav-tabs {
      max-width: 1140px;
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
    .tab-btn:hover { color: var(--text); border-color: var(--border-strong); }
    .tab-btn.active {
      background: linear-gradient(135deg, #e11d48, #be123c);
      color: #fff;
      border-color: transparent;
      box-shadow: 0 6px 20px var(--accent-glow);
    }

    main {
      max-width: 1140px;
      margin: 16px auto;
      padding: 0 16px;
    }
    .panel { display: none; animation: fadeIn 0.22s ease; }
    .panel.active { display: block; }
    @keyframes fadeIn { from { opacity: 0; transform: translateY(5px); } to { opacity: 1; transform: translateY(0); } }

    /* QUICK LEAGUE PILLS */
    .quick-pills {
      display: flex;
      gap: 7px;
      overflow-x: auto;
      padding-bottom: 12px;
      scrollbar-width: none;
    }
    .quick-pills::-webkit-scrollbar { display: none; }
    .q-pill {
      background: rgba(15, 23, 42, 0.75);
      border: 1px solid var(--border);
      color: #cbd5e1;
      padding: 6px 13px;
      border-radius: 999px;
      font-size: 0.79rem;
      font-weight: 600;
      cursor: pointer;
      white-space: nowrap;
      transition: all 0.15s;
    }
    .q-pill:hover, .q-pill.active {
      background: rgba(225, 29, 72, 0.18);
      border-color: rgba(225, 29, 72, 0.5);
      color: #fff;
    }

    .filter-bar {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
      gap: 12px;
      background: var(--surface);
      backdrop-filter: blur(12px);
      padding: 15px;
      border-radius: 16px;
      border: 1px solid var(--border);
      margin-bottom: 18px;
    }
    label {
      display: block;
      font-size: 0.72rem;
      color: var(--muted);
      margin-bottom: 5px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.05em;
    }
    select, input[type="text"], input[type="number"] {
      width: 100%;
      background: #070b14;
      color: var(--text);
      border: 1px solid var(--border);
      padding: 10px 13px;
      border-radius: 10px;
      font-size: 0.92rem;
      outline: none;
    }
    select:focus, input:focus { border-color: var(--accent); }

    .btn {
      background: linear-gradient(135deg, #e11d48, #be123c);
      color: #fff;
      border: none;
      padding: 11px 18px;
      border-radius: 10px;
      font-weight: 700;
      font-size: 0.89rem;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 7px;
      transition: transform 0.12s, box-shadow 0.15s;
      box-shadow: 0 4px 14px rgba(225, 29, 72, 0.25);
    }
    .btn:hover { transform: translateY(-1px); box-shadow: 0 6px 20px rgba(225, 29, 72, 0.38); }
    .btn-secondary {
      background: var(--surface-2);
      border: 1px solid var(--border-strong);
      color: var(--text);
      box-shadow: none;
    }
    .btn-secondary:hover { background: #1e293b; box-shadow: none; }
    .btn-sm { padding: 8px 13px; font-size: 0.82rem; border-radius: 9px; }

    /* MATCH CARDS GRID */
    .matches-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(335px, 1fr));
      gap: 14px;
    }
    .match-card {
      position: relative;
      overflow: hidden;
      background: linear-gradient(165deg, rgba(16, 24, 40, 0.94) 0%, rgba(9, 14, 24, 0.98) 100%);
      border: 1px solid var(--border);
      border-radius: 18px;
      padding: 16px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      gap: 14px;
      cursor: pointer;
      transition: transform 0.18s ease, border-color 0.18s ease, box-shadow 0.18s ease;
    }
    .match-card::before {
      content: "";
      position: absolute;
      top: 0; left: 0; right: 0;
      height: 3px;
      background: linear-gradient(90deg, var(--club-home, #e11d48), var(--club-away, #3b82f6));
    }
    .match-card:hover {
      transform: translateY(-3px);
      border-color: rgba(255, 255, 255, 0.25);
      box-shadow: 0 14px 32px rgba(0, 0, 0, 0.45);
    }
    .match-meta {
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 0.75rem;
      color: var(--muted);
      gap: 8px;
    }
    .kickoff-badge {
      background: rgba(255, 255, 255, 0.07);
      color: #f1f5f9;
      padding: 3px 9px;
      border-radius: 7px;
      font-weight: 700;
      white-space: nowrap;
    }
    .teams-showcase {
      display: flex;
      flex-direction: column;
      gap: 10px;
      margin: 4px 0;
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
      width: 32px;
      height: 32px;
      object-fit: contain;
      flex-shrink: 0;
      filter: drop-shadow(0 3px 6px rgba(0,0,0,0.45));
    }
    .crest-fallback {
      width: 32px;
      height: 32px;
      border-radius: 50%;
      background: linear-gradient(135deg, rgba(255,255,255,0.12), rgba(255,255,255,0.04));
      border: 1px solid rgba(255,255,255,0.15);
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 0.76rem;
      font-weight: 800;
      color: #e2e8f0;
      flex-shrink: 0;
    }
    .team-name {
      font-size: 1.02rem;
      font-weight: 700;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .team-rec {
      font-size: 0.74rem;
      color: var(--muted);
      background: rgba(255,255,255,0.05);
      padding: 2px 8px;
      border-radius: 6px;
      flex-shrink: 0;
    }
    .stadium-line {
      font-size: 0.77rem;
      color: #cbd5e1;
      display: flex;
      align-items: center;
      gap: 6px;
      padding-top: 9px;
      border-top: 1px solid rgba(148, 163, 184, 0.09);
    }

    /* FULL-SCREEN STADIUM BACKDROP OVERLAY */
    .modal-overlay {
      display: none;
      position: fixed;
      inset: 0;
      background: #04070d;
      z-index: 100;
      overflow-y: auto;
    }
    .modal-overlay.open { display: block; }

    /* Vollbild-Stadion-Hintergrund hinter dem gesamten Match-Center */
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
      filter: brightness(0.32) blur(10px) saturate(1.25);
      transform: scale(1.08);
      transition: opacity 0.4s ease;
    }
    .fullscreen-stadium-tint {
      position: absolute;
      inset: 0;
      background:
        radial-gradient(circle at 18% 18%, var(--home-glow, rgba(225,29,72,0.35)), transparent 55%),
        radial-gradient(circle at 82% 22%, var(--away-glow, rgba(59,130,246,0.3)), transparent 55%),
        linear-gradient(180deg, rgba(6,9,17,0.45) 0%, rgba(6,9,17,0.92) 70%, #060911 100%);
    }

    .match-center-shell {
      position: relative;
      z-index: 2;
      max-width: 900px;
      margin: 18px auto 50px;
      padding: 0 14px;
    }

    /* STADIUM PANORAMA STAGE */
    .stadium-stage {
      position: relative;
      border-radius: 22px;
      overflow: hidden;
      border: 1px solid rgba(255, 255, 255, 0.18);
      box-shadow: 0 24px 60px rgba(0, 0, 0, 0.7);
      background: #0b111e;
    }
    .stadium-panorama {
      position: relative;
      height: 240px;
      width: 100%;
      overflow: hidden;
    }
    .stadium-panorama img {
      width: 100%;
      height: 100%;
      object-fit: cover;
      object-position: center;
      filter: brightness(0.84) contrast(1.06);
    }
    .stadium-panorama-fade {
      position: absolute;
      inset: 0;
      background: linear-gradient(180deg, rgba(6,9,17,0.35) 0%, rgba(6,9,17,0.15) 45%, rgba(11,17,30,0.98) 100%);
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
      background: rgba(6, 9, 17, 0.76);
      backdrop-filter: blur(12px);
      -webkit-backdrop-filter: blur(12px);
      border: 1px solid rgba(255, 255, 255, 0.22);
      color: #f8fafc;
      font-size: 0.8rem;
      font-weight: 700;
      padding: 6px 14px;
      border-radius: 999px;
    }

    /* BROADCAST MATCHUP HEADER (ÜBERLAPPEND AUF DEM STADION) */
    .broadcast-header {
      position: relative;
      z-index: 3;
      margin-top: -54px;
      padding: 0 20px 20px;
    }
    .matchup-glass {
      background: rgba(13, 20, 34, 0.84);
      backdrop-filter: blur(18px);
      -webkit-backdrop-filter: blur(18px);
      border: 1px solid rgba(255, 255, 255, 0.16);
      border-radius: 18px;
      padding: 18px 16px;
      display: grid;
      grid-template-columns: 1fr auto 1fr;
      align-items: center;
      gap: 14px;
      text-align: center;
      box-shadow: 0 12px 32px rgba(0, 0, 0, 0.45);
    }
    .b-team {
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 9px;
    }
    .crest-halo {
      width: 76px;
      height: 76px;
      border-radius: 50%;
      background: radial-gradient(circle, rgba(255,255,255,0.14) 0%, rgba(255,255,255,0.03) 70%);
      border: 2px solid var(--team-ring, rgba(255,255,255,0.22));
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 10px;
      box-shadow: 0 8px 24px rgba(0, 0, 0, 0.5);
    }
    .crest-halo img {
      width: 100%;
      height: 100%;
      object-fit: contain;
      filter: drop-shadow(0 3px 8px rgba(0,0,0,0.6));
    }
    .crest-halo-initials {
      font-size: 1.35rem;
      font-weight: 900;
      color: #f8fafc;
    }
    .b-team-name {
      font-size: 1.12rem;
      font-weight: 800;
      letter-spacing: -0.01em;
    }
    .b-team-role {
      font-size: 0.7rem;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: var(--muted);
      font-weight: 700;
    }
    .b-center {
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 6px;
    }
    .vs-pill {
      background: linear-gradient(135deg, #e11d48, #9f1239);
      color: #fff;
      padding: 5px 14px;
      border-radius: 999px;
      font-size: 0.8rem;
      font-weight: 900;
      letter-spacing: 0.08em;
      box-shadow: 0 4px 14px var(--accent-glow);
    }
    .b-kickoff {
      font-size: 0.84rem;
      font-weight: 700;
      color: #f1f5f9;
    }
    .b-league {
      font-size: 0.73rem;
      color: var(--muted);
    }

    /* INNER MATCH-CENTER SUB-TABS */
    .sub-tabs {
      display: flex;
      gap: 8px;
      margin-top: 14px;
      overflow-x: auto;
      scrollbar-width: none;
    }
    .sub-tabs::-webkit-scrollbar { display: none; }
    .sub-tab-btn {
      flex: 1;
      background: rgba(15, 23, 42, 0.78);
      border: 1px solid var(--border-strong);
      color: var(--muted);
      padding: 10px 14px;
      border-radius: 11px;
      font-size: 0.84rem;
      font-weight: 700;
      cursor: pointer;
      white-space: nowrap;
      transition: all 0.15s;
    }
    .sub-tab-btn.active {
      background: #f8fafc;
      color: #060911;
      border-color: #f8fafc;
    }
    .sub-panel { display: none; margin-top: 14px; }
    .sub-panel.active { display: block; animation: fadeIn 0.18s ease; }

    /* CLICKABLE ODDS STRIP */
    .odds-strip {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(115px, 1fr));
      gap: 8px;
      margin-top: 14px;
    }
    .odd-btn {
      background: rgba(9, 14, 24, 0.88);
      border: 1px solid var(--border-strong);
      border-radius: 11px;
      padding: 9px 10px;
      color: var(--text);
      cursor: pointer;
      text-align: center;
      transition: all 0.15s;
    }
    .odd-btn:hover {
      border-color: var(--green);
      background: rgba(16, 185, 129, 0.14);
      transform: translateY(-1px);
    }
    .odd-btn span { display: block; font-size: 0.72rem; color: var(--muted); }
    .odd-btn strong { font-size: 1.02rem; color: #fff; }

    /* CONTENT CARDS */
    .result-box {
      background: var(--surface);
      backdrop-filter: blur(14px);
      border: 1px solid var(--border);
      border-radius: 18px;
      padding: 20px;
      margin-top: 16px;
    }
    .glass-section {
      background: rgba(11, 17, 30, 0.86);
      backdrop-filter: blur(14px);
      border: 1px solid var(--border-strong);
      border-radius: 15px;
      padding: 17px;
      margin-bottom: 12px;
    }
    .glass-section h3 {
      font-size: 0.96rem;
      color: var(--gold);
      margin-bottom: 10px;
      display: flex;
      align-items: center;
      gap: 7px;
    }
    .formatted-text {
      font-size: 0.92rem;
      color: #e2e8f0;
      line-height: 1.65;
    }
    .formatted-text p { margin-bottom: 9px; }
    .formatted-text p:last-child { margin-bottom: 0; }

    .badge-safe {
      background: rgba(16, 185, 129, 0.18);
      color: #6ee7b7;
      border: 1px solid rgba(16, 185, 129, 0.38);
      padding: 1px 8px;
      border-radius: 6px;
      font-size: 0.8rem;
      font-weight: 700;
    }
    .badge-mid {
      background: rgba(245, 158, 11, 0.18);
      color: #fcd34d;
      border: 1px solid rgba(245, 158, 11, 0.38);
      padding: 1px 8px;
      border-radius: 6px;
      font-size: 0.8rem;
      font-weight: 700;
    }
    .badge-risk {
      background: rgba(239, 68, 68, 0.18);
      color: #fca5a5;
      border: 1px solid rgba(239, 68, 68, 0.38);
      padding: 1px 8px;
      border-radius: 6px;
      font-size: 0.8rem;
      font-weight: 700;
    }

    .bet-pick-card {
      background: linear-gradient(135deg, rgba(16, 25, 41, 0.95) 0%, rgba(12, 19, 32, 0.95) 100%);
      border: 1px solid var(--border-strong);
      border-left: 4px solid var(--green);
      border-radius: 12px;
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
      color: #cbd5e1;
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

    @media (max-width: 600px) {
      .stadium-panorama { height: 185px; }
      .broadcast-header { margin-top: -42px; padding: 0 12px 14px; }
      .crest-halo { width: 58px; height: 58px; padding: 8px; }
      .b-team-name { font-size: 0.94rem; }
      .matchup-glass { padding: 14px 10px; gap: 8px; }
    }
  </style>
</head>
<body>
  <header>
    <div class="header-inner">
      <div class="brand">
        <div class="brand-icon">🏟️</div>
        <span>Sporttip Match-Center</span>
        <span class="brand-badge">v3 • Broadcast</span>
      </div>
      <div class="status-pill"><span class="pulse-dot"></span> 24/7 Live</div>
    </div>
  </header>

  <nav class="nav-tabs">
    <button class="tab-btn active" onclick="switchTab('spiele', this)">⚽ Spiele & Stadien</button>
    <button class="tab-btn" onclick="switchTab('kombi', this)">🎟️ Kombi-Generator</button>
    <button class="tab-btn" onclick="switchTab('value', this)">🔥 Sharp-Money Value</button>
    <button class="tab-btn" onclick="switchTab('merkzettel', this)">🧾 Merkzettel (<span id="slipCount">0</span>)</button>
  </nav>

  <main>
    <!-- TAB 1: SPIELE & ANALYSE -->
    <section id="tab-spiele" class="panel active">
      <div class="quick-pills" id="quickPills">
        <button class="q-pill active" onclick="setQuickLeague('', this)">🌍 Alle Ligen</button>
        <button class="q-pill" onclick="setQuickLeague('Champions League', this)">⭐ Champions League</button>
        <button class="q-pill" onclick="setQuickLeague('Europa League', this)">🟠 Europa League</button>
        <button class="q-pill" onclick="setQuickLeague('Super League', this)">🇨🇭 Super League</button>
        <button class="q-pill" onclick="setQuickLeague('Bundesliga', this)">🇩🇪 Bundesliga</button>
        <button class="q-pill" onclick="setQuickLeague('Premier League', this)">🏴󠁧󠁢󠁥󠁮󠁧󠁿 Premier League</button>
        <button class="q-pill" onclick="setQuickLeague('La Liga', this)">🇪🇸 La Liga</button>
        <button class="q-pill" onclick="setQuickLeague('Serie A', this)">🇮🇹 Serie A</button>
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
          <button class="btn" style="width:100%;" onclick="loadMatches()">🔄 Aktualisieren</button>
        </div>
      </div>

      <div id="matchesContainer" class="matches-grid">
        <div class="loader">Lade bevorstehende Männer-Spiele & Vereinslogos...</div>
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

  <!-- FULLSCREEN STADIUM MATCH-CENTER OVERLAY -->
  <div id="analyseModal" class="modal-overlay">
    <div class="fullscreen-stadium-backdrop" id="fullscreenBackdrop">
      <img id="backdropImg" src="" alt="" />
      <div class="fullscreen-stadium-tint" id="backdropTint"></div>
    </div>
    <div class="match-center-shell" id="modalCard"></div>
  </div>

  <script>
    let searchTimer = null;
    let betSlip = JSON.parse(localStorage.getItem("sporttip_slip") || "[]");

    // Hochwertiges Flutlicht-Nachtstadion im Querformat als Fallback
    const DEFAULT_STADIUM_SVG = "data:image/svg+xml;utf8," + encodeURIComponent(`
      <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 540">
        <defs>
          <radialGradient id="spotL" cx="18%" cy="12%" r="52%">
            <stop offset="0%" stop-color="#ffffff" stop-opacity="0.45"/>
            <stop offset="100%" stop-color="#060911" stop-opacity="0"/>
          </radialGradient>
          <radialGradient id="spotR" cx="82%" cy="12%" r="52%">
            <stop offset="0%" stop-color="#ffffff" stop-opacity="0.45"/>
            <stop offset="100%" stop-color="#060911" stop-opacity="0"/>
          </radialGradient>
          <linearGradient id="turf" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#065f46" stop-opacity="0.72"/>
            <stop offset="100%" stop-color="#022c22" stop-opacity="0.98"/>
          </linearGradient>
        </defs>
        <rect width="1280" height="540" fill="#060911"/>
        <ellipse cx="640" cy="345" rx="610" ry="205" fill="none" stroke="#334155" stroke-width="36"/>
        <ellipse cx="640" cy="355" rx="555" ry="175" fill="none" stroke="#475569" stroke-width="14" stroke-dasharray="10 6"/>
        <ellipse cx="640" cy="370" rx="510" ry="155" fill="url(#turf)" stroke="#10b981" stroke-opacity="0.55" stroke-width="2.5"/>
        <line x1="640" y1="215" x2="640" y2="525" stroke="#10b981" stroke-opacity="0.4" stroke-width="2.5"/>
        <circle cx="640" cy="370" r="68" fill="none" stroke="#10b981" stroke-opacity="0.4" stroke-width="2.5"/>
        <rect width="1280" height="540" fill="url(#spotL)"/>
        <rect width="1280" height="540" fill="url(#spotR)"/>
      </svg>
    `);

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
          .replace(/🟢 Eher sicher/g, '<span class="badge-safe">🟢 Eher sicher</span>')
          .replace(/🟡 Mittel/g, '<span class="badge-mid">🟡 Mittel</span>')
          .replace(/🔴 Eher unsicher/g, '<span class="badge-risk">🔴 Eher unsicher</span>');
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

    function renderHaloCrest(logoUrl, teamName, ringColor) {
      const ini = getInitials(teamName);
      const inner = logoUrl
        ? `<img src="${escapeHtml(logoUrl)}" alt="" onerror="this.outerHTML='<span class=\\'crest-halo-initials\\'>${ini}</span>'" />`
        : `<span class="crest-halo-initials">${ini}</span>`;
      return `<div class="crest-halo" style="--team-ring:${escapeHtml(ringColor || "#e11d48")};">${inner}</div>`;
    }

    async function loadMatches() {
      const days = document.getElementById("daySelect").value;
      const leagueSelect = document.getElementById("leagueSelect");
      const currentLeague = leagueSelect.value;
      const q = document.getElementById("teamSearch").value.trim();
      const container = document.getElementById("matchesContainer");
      container.innerHTML = '<div class="loader">Lade bevorstehende Männer-Spiele & Vereinslogos...</div>';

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
            : `🏟️ Heimstadion ${escapeHtml(m.home_team)}`;

          card.innerHTML = `
            <div>
              <div class="match-meta">
                <span>🏆 ${escapeHtml(m.league)}</span>
                <span class="kickoff-badge">🕒 ${escapeHtml(m.kickoff)}</span>
              </div>
              <div class="teams-showcase">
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
            <div>
              <div class="stadium-line">${stadiumLabel}</div>
              <button class="btn btn-sm" style="width:100%; margin-top:10px;">🏟️ Stadion & Match-Center öffnen</button>
            </div>
          `;
          card.addEventListener("click", () => openAnalyse(m));
          container.appendChild(card);
        });
      } catch (err) {
        container.innerHTML = '<div class="loader">Fehler beim Laden der Spiele. Bitte kurz neu laden.</div>';
      }
    }

    function setFullscreenStadium(bgUrl, homeColor, awayColor) {
      const img = document.getElementById("backdropImg");
      const tint = document.getElementById("backdropTint");
      img.src = bgUrl || DEFAULT_STADIUM_SVG;
      img.onerror = () => { img.src = DEFAULT_STADIUM_SVG; };
      tint.style.setProperty("--home-glow", (homeColor || "#e11d48") + "55");
      tint.style.setProperty("--away-glow", (awayColor || "#3b82f6") + "45");
    }

    function buildStadiumStageHtml(info, stadiumObj = null) {
      const st = stadiumObj || {};
      const stName = st.name || info.venue_name || `Heimstadion ${info.home_team}`;
      const stCity = st.city || info.venue_city || "";
      const stCap = st.capacity ? ` • ${Number(st.capacity).toLocaleString("de-CH")} Plätze` : "";
      const bgUrl = st.image_url || DEFAULT_STADIUM_SVG;

      setFullscreenStadium(bgUrl, info.home_color, info.away_color);

      return `
        <div class="stadium-stage">
          <div class="stadium-panorama">
            <img src="${escapeHtml(bgUrl)}" alt="Heimstadion" onerror="this.src='${DEFAULT_STADIUM_SVG}'" />
            <div class="stadium-panorama-fade"></div>
            <div class="stage-top-controls">
              <div class="stadium-badge">🏟️ ${escapeHtml(stName)}${stCity ? " • " + escapeHtml(stCity) : ""}${escapeHtml(stCap)}</div>
              <button class="btn btn-secondary btn-sm" onclick="closeModal()">✕ Zurück zu den Spielen</button>
            </div>
          </div>

          <div class="broadcast-header">
            <div class="matchup-glass">
              <div class="b-team">
                ${renderHaloCrest(info.home_logo, info.home_team, info.home_color)}
                <div class="b-team-name">${escapeHtml(info.home_team)}</div>
                <div class="b-team-role">Heim</div>
              </div>
              <div class="b-center">
                <div class="vs-pill">VS</div>
                <div class="b-kickoff">${escapeHtml(info.kickoff || "")}</div>
                <div class="b-league">${escapeHtml(info.league || "")}</div>
              </div>
              <div class="b-team">
                ${renderHaloCrest(info.away_logo, info.away_team, info.away_color)}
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
          <div class="loader">🏟️ Lade Heimstadion-Foto, Vereinswappen, Quoten & Sporttip-Analyse...</div>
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
          ${buildStadiumStageHtml(d, d.stadium)}

          ${oddsHtml ? `<div class="odds-strip">${oddsHtml}</div>` : ""}

          <div class="sub-tabs">
            <button class="sub-tab-btn active" onclick="switchSubTab('kritik', this)">🔍 Kritiker-Check & Quoten</button>
            <button class="sub-tab-btn" onclick="switchSubTab('maerkte', this)">🎯 Sporttip-Wettmärkte (Top 3)</button>
            <button class="sub-tab-btn" onclick="switchSubTab('spieler', this)">👟 Torschützen & Vorlagen</button>
          </div>

          <div id="sub-kritik" class="sub-panel active">
            <div class="glass-section">
              <h3>🔍 Gnadenloser Kritiker-Check & Value-Analyse</h3>
              <div class="formatted-text">${formatRichText(json.analysis)}</div>
            </div>
          </div>

          <div id="sub-maerkte" class="sub-panel">
            <div class="glass-section">
              <h3>🎯 Beste Sporttip-Märkte (Klicken für Merkzettel)</h3>
              ${parseBetCards(json.bets, d.match)}
            </div>
          </div>

          <div id="sub-spieler" class="sub-panel">
            <div class="glass-section">
              <h3>⚽ Sporttip: Spieler erzielt ein Tor</h3>
              <div class="formatted-text">${formatRichText(json.goal_players)}</div>
            </div>
            <div class="glass-section">
              <h3>👟 Sporttip: Spieler Torvorlagen</h3>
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
          <div class="glass-section" style="margin-top:14px;">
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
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

    @app.get("/api/sporttip-check")
    async def api_sporttip_check(
        team: str = Query(...),
        avoid: str = Query(""),
    ):
        result = await asyncio.to_thread(engine.generate_sporttip_alternatives, team, avoid)
        return {"result": result}

    return app


HTML_PAGE = r"""<!DOCTYPE html>
<html lang="de-CH">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0" />
  <meta name="theme-color" content="#0b1322" />
  <meta name="apple-mobile-web-app-capable" content="yes" />
  <title>Sporttip Match-Center • Schweiz</title>
  <style>
    :root {
      --bg-base: #0a111e;
      --glass-bg: rgba(18, 25, 40, 0.48);
      --glass-bg-hover: rgba(26, 36, 56, 0.62);
      --glass-bg-strong: rgba(14, 20, 33, 0.66);
      --glass-input: rgba(8, 13, 22, 0.55);
      --glass-border: rgba(255, 255, 255, 0.16);
      --glass-border-hover: rgba(255, 255, 255, 0.30);
      --glass-specular: inset 0 1px 0 rgba(255, 255, 255, 0.24), inset 0 0 0 0.5px rgba(255, 255, 255, 0.08);
      --glass-shadow: 0 14px 38px rgba(0, 0, 0, 0.36);
      --blur-main: blur(28px) saturate(185%);
      --blur-pill: blur(20px) saturate(170%);
      --swiss-red: #e0281b;
      --swiss-red-hover: #c81e12;
      --alpine-green: #22c55e;
      --text: #ffffff;
      --text-secondary: rgba(241, 245, 249, 0.88);
      --muted: rgba(203, 213, 225, 0.72);
      --font-apple: -apple-system, BlinkMacSystemFont, "SF Pro Display", "SF Pro Text", "Segoe UI", Roboto, sans-serif;
    }

    *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }

    body {
      font-family: var(--font-apple);
      background-color: var(--bg-base);
      color: var(--text);
      line-height: 1.5;
      min-height: 100vh;
      padding-bottom: 96px;
      -webkit-font-smoothing: antialiased;
    }

    /* FULL-VIEWPORT SWISS ALPS WALLPAPER (VISIBLE THROUGH GLASS CARDS) */
    .alpine-wallpaper {
      position: fixed;
      inset: 0;
      z-index: 0;
      pointer-events: none;
      overflow: hidden;
      background: linear-gradient(180deg, #0c182c 0%, #162b49 36%, #243f66 64%, #0d1523 100%);
    }
    .alpine-svg-scene {
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
    }
    .alpine-photo-layer {
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
      object-fit: cover;
      object-position: center 42%;
      opacity: 0.62;
      filter: contrast(1.06) saturate(1.12);
      transition: opacity 0.5s ease;
    }
    .alpine-atmosphere-scrim {
      position: absolute;
      inset: 0;
      background:
        radial-gradient(ellipse at 50% 18%, rgba(125, 175, 245, 0.14), transparent 62%),
        linear-gradient(
          180deg,
          rgba(8, 14, 26, 0.34) 0%,
          rgba(10, 17, 30, 0.24) 45%,
          rgba(8, 13, 23, 0.68) 100%
        );
    }

    /* APPLE FROSTED GLASS HEADER */
    header {
      position: sticky;
      top: 0;
      z-index: 40;
      background: rgba(13, 19, 32, 0.52);
      backdrop-filter: var(--blur-main);
      -webkit-backdrop-filter: var(--blur-main);
      border-bottom: 1px solid var(--glass-border);
      box-shadow: 0 4px 24px rgba(0, 0, 0, 0.22);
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
      font-weight: 700;
      font-size: 1.08rem;
      letter-spacing: -0.02em;
    }
    .swiss-crest {
      width: 30px;
      height: 30px;
      border-radius: 8px;
      background: linear-gradient(145deg, #ef3326, #c61c10);
      display: flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
      box-shadow: 0 3px 10px rgba(224, 40, 27, 0.35), inset 0 1px 0 rgba(255, 255, 255, 0.35);
    }
    .brand-sub {
      font-size: 0.74rem;
      font-weight: 500;
      color: var(--muted);
      padding-left: 10px;
      border-left: 1px solid rgba(255, 255, 255, 0.18);
    }
    .live-indicator {
      display: inline-flex;
      align-items: center;
      gap: 7px;
      font-size: 0.76rem;
      font-weight: 600;
      color: #ffffff;
      background: rgba(255, 255, 255, 0.10);
      backdrop-filter: var(--blur-pill);
      -webkit-backdrop-filter: var(--blur-pill);
      border: 1px solid rgba(255, 255, 255, 0.18);
      box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.22);
      padding: 5px 12px;
      border-radius: 999px;
      white-space: nowrap;
    }
    .live-dot {
      width: 7px;
      height: 7px;
      border-radius: 50%;
      background: #34d399;
      box-shadow: 0 0 8px #34d399;
    }

    /* HERO TITLE */
    .hero-banner {
      position: relative;
      z-index: 2;
      max-width: 1160px;
      margin: 22px auto 0;
      padding: 0 16px;
    }
    .hero-title {
      font-size: 1.55rem;
      font-weight: 700;
      letter-spacing: -0.028em;
      color: #ffffff;
      text-shadow: 0 2px 16px rgba(0, 0, 0, 0.45);
    }
    .hero-subtitle {
      font-size: 0.86rem;
      color: var(--text-secondary);
      margin-top: 3px;
      text-shadow: 0 1px 10px rgba(0, 0, 0, 0.45);
    }

    /* APPLE SEGMENTED GLASS NAVIGATION */
    .nav-wrap {
      position: relative;
      z-index: 2;
      max-width: 1160px;
      margin: 16px auto 0;
      padding: 0 16px;
    }
    .nav-tabs {
      display: inline-flex;
      max-width: 100%;
      gap: 4px;
      padding: 5px;
      border-radius: 16px;
      background: rgba(15, 22, 36, 0.48);
      backdrop-filter: var(--blur-main);
      -webkit-backdrop-filter: var(--blur-main);
      border: 1px solid var(--glass-border);
      box-shadow: var(--glass-shadow), var(--glass-specular);
      overflow-x: auto;
      scrollbar-width: none;
    }
    .nav-tabs::-webkit-scrollbar { display: none; }
    .tab-btn {
      display: inline-flex;
      align-items: center;
      gap: 7px;
      background: transparent;
      color: var(--muted);
      border: 1px solid transparent;
      padding: 8px 15px;
      border-radius: 12px;
      font-family: inherit;
      font-weight: 600;
      font-size: 0.85rem;
      cursor: pointer;
      white-space: nowrap;
      transition: all 0.18s ease;
    }
    .tab-btn:hover {
      color: #ffffff;
      background: rgba(255, 255, 255, 0.07);
    }
    .tab-btn.active {
      background: rgba(255, 255, 255, 0.18);
      color: #ffffff;
      border-color: rgba(255, 255, 255, 0.24);
      box-shadow: 0 4px 14px rgba(0, 0, 0, 0.2), inset 0 1px 0 rgba(255, 255, 255, 0.32);
    }
    .tab-count {
      background: var(--swiss-red);
      color: #ffffff;
      padding: 1px 7px;
      border-radius: 999px;
      font-size: 0.72rem;
      font-weight: 700;
    }

    main {
      position: relative;
      z-index: 2;
      max-width: 1160px;
      margin: 16px auto;
      padding: 0 16px;
    }
    .panel { display: none; animation: fadeIn 0.2s ease; }
    .panel.active { display: block; }
    @keyframes fadeIn { from { opacity: 0; transform: translateY(5px); } to { opacity: 1; transform: translateY(0); } }

    /* GLASS PILLS */
    .quick-pills {
      display: flex;
      gap: 7px;
      overflow-x: auto;
      padding-bottom: 12px;
      scrollbar-width: none;
    }
    .quick-pills::-webkit-scrollbar { display: none; }
    .q-pill {
      background: rgba(18, 25, 40, 0.46);
      backdrop-filter: var(--blur-pill);
      -webkit-backdrop-filter: var(--blur-pill);
      border: 1px solid var(--glass-border);
      box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.16);
      color: var(--text-secondary);
      padding: 6px 14px;
      border-radius: 999px;
      font-family: inherit;
      font-size: 0.79rem;
      font-weight: 600;
      cursor: pointer;
      white-space: nowrap;
      transition: all 0.16s ease;
    }
    .q-pill:hover {
      background: rgba(255, 255, 255, 0.14);
      color: #ffffff;
    }
    .q-pill.active {
      background: rgba(255, 255, 255, 0.22);
      border-color: rgba(255, 255, 255, 0.36);
      color: #ffffff;
      box-shadow: 0 4px 14px rgba(0, 0, 0, 0.22), inset 0 1px 0 rgba(255, 255, 255, 0.35);
    }

    /* APPLE GLASS FILTER BAR */
    .filter-bar {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(195px, 1fr));
      gap: 12px;
      background: var(--glass-bg);
      backdrop-filter: var(--blur-main);
      -webkit-backdrop-filter: var(--blur-main);
      padding: 16px;
      border-radius: 20px;
      border: 1px solid var(--glass-border);
      box-shadow: var(--glass-shadow), var(--glass-specular);
      margin-bottom: 18px;
    }
    label {
      display: block;
      font-size: 0.71rem;
      color: var(--muted);
      margin-bottom: 5px;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.05em;
    }
    select, input[type="text"], input[type="number"] {
      width: 100%;
      background: var(--glass-input);
      color: #ffffff;
      border: 1px solid rgba(255, 255, 255, 0.14);
      padding: 10px 13px;
      border-radius: 12px;
      font-family: inherit;
      font-size: 0.9rem;
      outline: none;
      transition: border-color 0.15s, background 0.15s;
    }
    select option {
      background: #101827;
      color: #ffffff;
    }
    select:focus, input:focus {
      border-color: rgba(255, 255, 255, 0.42);
      background: rgba(12, 18, 30, 0.75);
    }

    .btn {
      background: linear-gradient(180deg, #ea3326 0%, #c91e12 100%);
      color: #ffffff;
      border: 1px solid rgba(255, 255, 255, 0.22);
      box-shadow: 0 6px 18px rgba(224, 40, 27, 0.32), inset 0 1px 0 rgba(255, 255, 255, 0.32);
      padding: 10px 16px;
      border-radius: 12px;
      font-family: inherit;
      font-weight: 600;
      font-size: 0.87rem;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 7px;
      transition: transform 0.12s ease, filter 0.15s ease;
    }
    .btn:hover { filter: brightness(1.07); transform: translateY(-1px); }
    .btn:active { transform: scale(0.99); }
    .btn-secondary {
      background: rgba(255, 255, 255, 0.11);
      backdrop-filter: var(--blur-pill);
      -webkit-backdrop-filter: var(--blur-pill);
      border: 1px solid rgba(255, 255, 255, 0.20);
      box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.22);
      color: #ffffff;
    }
    .btn-secondary:hover { background: rgba(255, 255, 255, 0.18); }
    .btn-sm { padding: 7px 12px; font-size: 0.8rem; border-radius: 10px; }

    /* APPLE LIQUID GLASS MATCH CARDS */
    .matches-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
      gap: 14px;
    }
    .match-card {
      position: relative;
      overflow: hidden;
      background: var(--glass-bg);
      backdrop-filter: var(--blur-main);
      -webkit-backdrop-filter: var(--blur-main);
      border: 1px solid var(--glass-border);
      box-shadow: var(--glass-shadow), var(--glass-specular);
      border-radius: 22px;
      padding: 17px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      gap: 14px;
      cursor: pointer;
      transition: transform 0.18s ease, border-color 0.18s ease, background 0.18s ease, box-shadow 0.18s ease;
    }
    .match-card:hover {
      transform: translateY(-3px);
      background: var(--glass-bg-hover);
      border-color: var(--glass-border-hover);
      box-shadow: 0 20px 44px rgba(0, 0, 0, 0.44), inset 0 1px 0 rgba(255, 255, 255, 0.34);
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
      background: rgba(255, 255, 255, 0.11);
      border: 1px solid rgba(255, 255, 255, 0.14);
      color: #ffffff;
      padding: 3px 9px;
      border-radius: 999px;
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
      width: 31px;
      height: 31px;
      object-fit: contain;
      flex-shrink: 0;
      filter: drop-shadow(0 2px 6px rgba(0, 0, 0, 0.35));
    }
    .crest-fallback {
      width: 31px;
      height: 31px;
      border-radius: 50%;
      background: rgba(255, 255, 255, 0.10);
      border: 1px solid rgba(255, 255, 255, 0.20);
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 0.72rem;
      font-weight: 700;
      color: #ffffff;
      flex-shrink: 0;
    }
    .team-name {
      font-size: 0.99rem;
      font-weight: 700;
      letter-spacing: -0.015em;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .team-rec {
      font-variant-numeric: tabular-nums;
      font-size: 0.72rem;
      color: var(--text-secondary);
      background: rgba(255, 255, 255, 0.08);
      padding: 2px 8px;
      border-radius: 6px;
      flex-shrink: 0;
    }
    .card-footer {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      padding-top: 10px;
      border-top: 1px solid rgba(255, 255, 255, 0.10);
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
      font-weight: 600;
      color: #ffffff;
      background: rgba(255, 255, 255, 0.10);
      padding: 4px 10px;
      border-radius: 999px;
      border: 1px solid rgba(255, 255, 255, 0.14);
      white-space: nowrap;
      flex-shrink: 0;
    }

    /* FULL-SCREEN APPLE GLASS MATCH-CENTER MODAL */
    .modal-overlay {
      display: none;
      position: fixed;
      inset: 0;
      background: rgba(6, 10, 18, 0.65);
      backdrop-filter: blur(18px);
      -webkit-backdrop-filter: blur(18px);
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
      opacity: 0.45;
      filter: blur(22px) saturate(1.35);
      transform: scale(1.08);
    }
    .fullscreen-stadium-tint {
      position: absolute;
      inset: 0;
      background: linear-gradient(180deg, rgba(10, 16, 28, 0.35) 0%, rgba(10, 16, 28, 0.85) 100%);
    }

    .match-center-shell {
      position: relative;
      z-index: 2;
      max-width: 900px;
      margin: 20px auto 56px;
      padding: 0 14px;
    }

    .stadium-stage {
      position: relative;
      border-radius: 26px;
      overflow: hidden;
      border: 1px solid rgba(255, 255, 255, 0.22);
      background: rgba(16, 23, 38, 0.55);
      backdrop-filter: var(--blur-main);
      -webkit-backdrop-filter: var(--blur-main);
      box-shadow: 0 24px 60px rgba(0, 0, 0, 0.5), var(--glass-specular);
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
      filter: brightness(0.86) contrast(1.04);
    }
    .stadium-panorama-fade {
      position: absolute;
      inset: 0;
      background: linear-gradient(180deg, rgba(10, 16, 28, 0.25) 0%, rgba(10, 16, 28, 0.08) 45%, rgba(16, 23, 38, 0.92) 100%);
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
      background: rgba(14, 20, 34, 0.56);
      backdrop-filter: var(--blur-pill);
      -webkit-backdrop-filter: var(--blur-pill);
      border: 1px solid rgba(255, 255, 255, 0.22);
      box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.25);
      color: #ffffff;
      font-size: 0.78rem;
      font-weight: 600;
      padding: 6px 14px;
      border-radius: 999px;
    }

    .broadcast-header {
      position: relative;
      z-index: 3;
      margin-top: -54px;
      padding: 0 18px 18px;
    }
    .matchup-glass {
      background: rgba(22, 30, 48, 0.56);
      backdrop-filter: blur(32px) saturate(190%);
      -webkit-backdrop-filter: blur(32px) saturate(190%);
      border: 1px solid rgba(255, 255, 255, 0.22);
      box-shadow: 0 14px 36px rgba(0, 0, 0, 0.35), inset 0 1px 0 rgba(255, 255, 255, 0.28);
      border-radius: 20px;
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
      border-radius: 18px;
      background: rgba(255, 255, 255, 0.10);
      border: 1px solid rgba(255, 255, 255, 0.22);
      box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.25);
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
      color: #ffffff;
    }
    .b-team-name {
      font-size: 1.08rem;
      font-weight: 700;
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
      background: rgba(255, 255, 255, 0.14);
      border: 1px solid rgba(255, 255, 255, 0.22);
      color: #ffffff;
      padding: 4px 12px;
      border-radius: 999px;
      font-size: 0.74rem;
      font-weight: 700;
      letter-spacing: 0.1em;
    }
    .b-kickoff {
      font-variant-numeric: tabular-nums;
      font-size: 0.84rem;
      font-weight: 700;
      color: #ffffff;
    }
    .b-league {
      font-size: 0.72rem;
      color: var(--muted);
    }

    /* INNER APPLE SEGMENTED SUB-TABS */
    .sub-tabs {
      display: flex;
      gap: 5px;
      margin-top: 14px;
      padding: 5px;
      border-radius: 15px;
      background: rgba(16, 23, 38, 0.56);
      backdrop-filter: var(--blur-main);
      -webkit-backdrop-filter: var(--blur-main);
      border: 1px solid var(--glass-border);
      box-shadow: var(--glass-specular);
      overflow-x: auto;
      scrollbar-width: none;
    }
    .sub-tabs::-webkit-scrollbar { display: none; }
    .sub-tab-btn {
      flex: 1;
      background: transparent;
      border: 1px solid transparent;
      color: var(--muted);
      padding: 9px 14px;
      border-radius: 11px;
      font-family: inherit;
      font-size: 0.83rem;
      font-weight: 600;
      cursor: pointer;
      white-space: nowrap;
      transition: all 0.16s ease;
    }
    .sub-tab-btn:hover { color: #ffffff; }
    .sub-tab-btn.active {
      background: rgba(255, 255, 255, 0.20);
      color: #ffffff;
      border-color: rgba(255, 255, 255, 0.26);
      box-shadow: 0 4px 12px rgba(0, 0, 0, 0.22), inset 0 1px 0 rgba(255, 255, 255, 0.30);
    }
    .sub-panel { display: none; margin-top: 12px; }
    .sub-panel.active { display: block; animation: fadeIn 0.18s ease; }

    /* CLICKABLE GLASS ODDS STRIP */
    .odds-strip {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
      gap: 9px;
      margin-top: 14px;
    }
    .odd-btn {
      background: rgba(18, 26, 42, 0.58);
      backdrop-filter: var(--blur-main);
      -webkit-backdrop-filter: var(--blur-main);
      border: 1px solid var(--glass-border);
      box-shadow: var(--glass-specular);
      border-radius: 14px;
      padding: 10px 11px;
      color: #ffffff;
      cursor: pointer;
      text-align: center;
      transition: all 0.15s ease;
    }
    .odd-btn:hover {
      border-color: rgba(52, 211, 153, 0.55);
      background: rgba(34, 197, 94, 0.18);
      transform: translateY(-1px);
    }
    .odd-btn span {
      display: block;
      font-size: 0.71rem;
      color: var(--muted);
      margin-bottom: 2px;
    }
    .odd-btn strong {
      font-variant-numeric: tabular-nums;
      font-size: 1.02rem;
      color: #ffffff;
    }

    /* GLASS CONTENT SECTIONS */
    .result-box {
      background: var(--glass-bg);
      backdrop-filter: var(--blur-main);
      -webkit-backdrop-filter: var(--blur-main);
      border: 1px solid var(--glass-border);
      box-shadow: var(--glass-shadow), var(--glass-specular);
      border-radius: 22px;
      padding: 20px;
      margin-top: 16px;
    }
    .glass-section {
      background: var(--glass-bg-strong);
      backdrop-filter: var(--blur-main);
      -webkit-backdrop-filter: var(--blur-main);
      border: 1px solid var(--glass-border);
      box-shadow: var(--glass-shadow), var(--glass-specular);
      border-radius: 20px;
      padding: 19px;
      margin-bottom: 12px;
    }
    .glass-section h3 {
      font-size: 0.95rem;
      font-weight: 700;
      color: #ffffff;
      margin-bottom: 11px;
      padding-bottom: 9px;
      border-bottom: 1px solid rgba(255, 255, 255, 0.12);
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
      background: rgba(34, 197, 94, 0.22);
      color: #86efac;
      border: 1px solid rgba(34, 197, 94, 0.40);
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 0.76rem;
      font-weight: 600;
    }
    .badge-mid {
      background: rgba(245, 158, 11, 0.22);
      color: #fcd34d;
      border: 1px solid rgba(245, 158, 11, 0.40);
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 0.76rem;
      font-weight: 600;
    }
    .badge-risk {
      background: rgba(239, 68, 68, 0.22);
      color: #fca5a5;
      border: 1px solid rgba(239, 68, 68, 0.40);
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 0.76rem;
      font-weight: 600;
    }

    .bet-pick-card {
      background: rgba(255, 255, 255, 0.06);
      border: 1px solid rgba(255, 255, 255, 0.14);
      box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.16);
      border-radius: 15px;
      padding: 14px 15px;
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
      color: var(--text-secondary);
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
      background: rgba(255, 255, 255, 0.06);
      border: 1px solid rgba(255, 255, 255, 0.14);
      padding: 12px 14px;
      border-radius: 14px;
      margin-bottom: 8px;
    }

    /* APPLE GLASS TOAST */
    .toast {
      position: fixed;
      bottom: 22px;
      right: 22px;
      z-index: 200;
      background: rgba(24, 34, 52, 0.78);
      backdrop-filter: var(--blur-main);
      -webkit-backdrop-filter: var(--blur-main);
      color: #ffffff;
      border: 1px solid rgba(255, 255, 255, 0.24);
      box-shadow: 0 14px 34px rgba(0, 0, 0, 0.45), inset 0 1px 0 rgba(255, 255, 255, 0.3);
      padding: 11px 18px;
      border-radius: 999px;
      font-size: 0.84rem;
      font-weight: 600;
      opacity: 0;
      transform: translateY(10px);
      pointer-events: none;
      transition: all 0.22s ease;
    }
    .toast.show {
      opacity: 1;
      transform: translateY(0);
    }

    @media (max-width: 600px) {
      .stadium-panorama { height: 185px; }
      .broadcast-header { margin-top: -40px; padding: 0 12px 14px; }
      .crest-halo { width: 56px; height: 56px; padding: 8px; border-radius: 14px; }
      .b-team-name { font-size: 0.93rem; }
      .matchup-glass { padding: 14px 10px; gap: 8px; }
      .hero-title { font-size: 1.25rem; }
    }
  </style>
</head>
<body>
  <!-- FULL-SCREEN SWISS ALPS & MATTERHORN BACKDROP -->
  <div class="alpine-wallpaper">
    <!-- Multi-layered Swiss Alps Twilight Scene (always rendered immediately, zero external failure) -->
    <svg class="alpine-svg-scene" viewBox="0 0 1440 900" preserveAspectRatio="xMidYMid slice">
      <defs>
        <linearGradient id="alpineSky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#091324"/>
          <stop offset="35%" stop-color="#14294a"/>
          <stop offset="68%" stop-color="#274773"/>
          <stop offset="100%" stop-color="#0b1322"/>
        </linearGradient>
        <radialGradient id="alpineGlow" cx="34%" cy="32%" r="48%">
          <stop offset="0%" stop-color="#93c5fd" stop-opacity="0.32"/>
          <stop offset="55%" stop-color="#60a5fa" stop-opacity="0.10"/>
          <stop offset="100%" stop-color="#0b1322" stop-opacity="0"/>
        </radialGradient>
        <linearGradient id="farRidge" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#35537d" stop-opacity="0.72"/>
          <stop offset="100%" stop-color="#16253d" stop-opacity="0.92"/>
        </linearGradient>
        <linearGradient id="matterhornSun" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stop-color="#e2e8f0" stop-opacity="0.78"/>
          <stop offset="55%" stop-color="#94a3b8" stop-opacity="0.45"/>
          <stop offset="100%" stop-color="#334155" stop-opacity="0.75"/>
        </linearGradient>
        <linearGradient id="matterhornShadow" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#1e2f4d"/>
          <stop offset="100%" stop-color="#0c1526"/>
        </linearGradient>
        <linearGradient id="valleyMist" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#cbd5e1" stop-opacity="0"/>
          <stop offset="50%" stop-color="#cbd5e1" stop-opacity="0.20"/>
          <stop offset="100%" stop-color="#0b1322" stop-opacity="0"/>
        </linearGradient>
        <linearGradient id="frontRidge" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#111c2e"/>
          <stop offset="100%" stop-color="#070c16"/>
        </linearGradient>
      </defs>

      <rect width="1440" height="900" fill="url(#alpineSky)"/>
      <rect width="1440" height="900" fill="url(#alpineGlow)"/>

      <!-- Ferne Berner & Walliser Viertausender -->
      <polygon points="-40,560 120,390 250,455 410,335 580,430 740,310 910,415 1080,295 1260,395 1480,325 1480,900 -40,900" fill="url(#farRidge)"/>

      <!-- Matterhorn Hauptmassiv (links-zentral) & Jungfrau-Grat (rechts) -->
      <polygon points="140,640 315,435 435,205 470,222 595,465 760,360 955,235 1130,385 1310,275 1480,420 1480,900 140,900" fill="url(#matterhornShadow)"/>
      <polygon points="435,205 472,222 595,465 520,520 452,415 435,205" fill="url(#matterhornSun)"/>
      <polygon points="955,235 1035,345 975,430 925,355" fill="url(#matterhornSun)" opacity="0.65"/>
      <polygon points="1310,275 1390,375 1330,455 1280,380" fill="url(#matterhornSun)" opacity="0.58"/>

      <!-- Talnebel zwischen den Bergketten -->
      <rect x="0" y="430" width="1440" height="190" fill="url(#valleyMist)"/>

      <!-- Vordere Alpenkette -->
      <polygon points="-40,680 190,520 390,605 630,485 870,590 1120,475 1340,575 1480,515 1480,900 -40,900" fill="url(#frontRidge)"/>
    </svg>

    <!-- Echtes Schweizer Alpen-Foto als weiche Fototextur darüber -->
    <img
      class="alpine-photo-layer"
      src="https://images.unsplash.com/photo-1531366936337-7c912a4589a7?auto=format&fit=crop&w=1920&q=80"
      alt="Schweizer Alpen"
      onerror="this.style.display='none'"
    />
    <div class="alpine-atmosphere-scrim"></div>
  </div>

  <header>
    <div class="header-inner">
      <div class="brand">
        <div class="swiss-crest" aria-label="Schweiz">
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
            <rect x="6.5" y="2.5" width="3" height="11" rx="0.6" fill="#ffffff"/>
            <rect x="2.5" y="6.5" width="11" height="3" rx="0.6" fill="#ffffff"/>
          </svg>
        </div>
        <span>Sporttip Match-Center</span>
        <span class="brand-sub">Schweiz • Analyse</span>
      </div>
      <div class="live-indicator"><span class="live-dot"></span> Live-Quoten</div>
    </div>
  </header>

  <div class="hero-banner">
    <h1 class="hero-title">Spielplan &amp; Wettmarkt-Analyse</h1>
    <p class="hero-subtitle">Bevorstehende Männer-Profi-Spiele mit Sporttip-Märkten, Quotenvergleich und Kader-Check</p>
  </div>

  <div class="nav-wrap">
    <nav class="nav-tabs">
      <button class="tab-btn active" onclick="switchTab('spiele', this)">
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><path d="M12 6l3 4-1.5 4.5h-3L9 10z"/></svg>
        Spiele &amp; Stadien
      </button>
      <button class="tab-btn" onclick="switchTab('kombi', this)">
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="16" rx="3"/><path d="M7 8h10M7 12h10M7 16h6"/></svg>
        Kombi-Generator
      </button>
      <button class="tab-btn" onclick="switchTab('value', this)">
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="22 7 13.5 15.5 8.5 10.5 2 17"/><polyline points="16 7 22 7 22 13"/></svg>
        Quoten-Value
      </button>
      <button class="tab-btn" onclick="switchTab('sporttip', this)">
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/></svg>
        Sporttip-Abgleich
      </button>
      <button class="tab-btn" onclick="switchTab('merkzettel', this)">
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 5H7a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-2"/><rect x="9" y="3" width="6" height="4" rx="1"/></svg>
        Merkzettel <span class="tab-count" id="slipCount">0</span>
      </button>
    </nav>
  </div>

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
        <div class="loader">Lade bevorstehende Partien...</div>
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

    <!-- TAB 4: SPORTTIP-ABGLEICH -->
    <section id="tab-sporttip" class="panel">
      <div class="result-box" style="margin-top:0;">
        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; margin-bottom:14px;">
          <div>
            <h2 style="font-size:1.08rem;">Sporttip-Analyse &amp; Nachbau-Vorschläge</h2>
            <p style="color:var(--muted); font-size:0.86rem;">
              Öffne Sporttip parallel, lass ein Spiel analysieren und erhalte abwechslungsreiche Tipps (CHF 1.– bis CHF 10.–) zum Nachbauen.
            </p>
          </div>
          <a class="btn btn-secondary btn-sm" href="https://www.sporttip.ch" target="_blank" rel="noopener noreferrer" style="text-decoration:none;">
            Sporttip öffnen &rarr;
          </a>
        </div>

        <div class="filter-bar" style="margin-bottom:14px;">
          <div>
            <label>Team oder Spiel</label>
            <input type="text" id="stTeamInput" placeholder="z. B. FC Basel, Arsenal..." />
          </div>
          <div>
            <label>Bisherige Routine vermeiden (optional)</label>
            <input type="text" id="stAvoidInput" placeholder="z. B. immer Heimsieg oder Over 2.5" />
          </div>
          <div style="display:flex; align-items:flex-end;">
            <button class="btn" style="width:100%;" onclick="runSporttipCheck()">Tipps zum Nachbauen erstellen</button>
          </div>
        </div>

        <div id="sporttipResult"></div>
      </div>
    </section>

    <!-- TAB 5: MERKZETTEL -->
    <section id="tab-merkzettel" class="panel">
      <div class="result-box" style="margin-top:0;">
        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; margin-bottom:14px;">
          <h2 style="font-size:1.08rem;">Persönlicher Sporttip-Merkzettel</h2>
          <button class="btn btn-secondary btn-sm" onclick="clearSlip()">Alle entfernen</button>
        </div>
        <div id="slipItems"></div>
        <div style="display:grid; grid-template-columns: 1fr 1fr; gap:12px; margin-top:14px; padding-top:14px; border-top:1px solid rgba(255,255,255,0.12);">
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

  <!-- FULLSCREEN APPLE GLASS MATCH-CENTER OVERLAY -->
  <div id="analyseModal" class="modal-overlay">
    <div class="fullscreen-stadium-backdrop" id="fullscreenBackdrop">
      <img id="backdropImg" src="" alt="" />
      <div class="fullscreen-stadium-tint"></div>
    </div>
    <div class="match-center-shell" id="modalCard"></div>
  </div>

  <!-- APPLE GLASS TOAST -->
  <div id="toast" class="toast">Zum Merkzettel hinzugefügt</div>

  <script>
    let searchTimer = null;
    let toastTimer = null;
    let betSlip = JSON.parse(localStorage.getItem("sporttip_slip") || "[]");

    // Schweizer Alpen-Panorama bei Dämmerung als Fallback ohne Stadionfoto
    const DEFAULT_STADIUM_SVG = "data:image/svg+xml;utf8," + encodeURIComponent(`
      <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1440 520">
        <defs>
          <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#11223d"/>
            <stop offset="55%" stop-color="#1f3b63"/>
            <stop offset="100%" stop-color="#0d1523"/>
          </linearGradient>
          <linearGradient id="snow" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stop-color="#f1f5f9" stop-opacity="0.72"/>
            <stop offset="100%" stop-color="#64748b" stop-opacity="0.45"/>
          </linearGradient>
        </defs>
        <rect width="1440" height="520" fill="url(#sky)"/>
        <polygon points="0,390 190,220 350,295 510,115 690,280 910,130 1130,265 1310,180 1440,265 1440,520 0,520" fill="#172742"/>
        <polygon points="510,115 548,132 690,280 595,335 525,255" fill="url(#snow)"/>
        <polygon points="910,130 985,220 935,285 885,225" fill="url(#snow)" opacity="0.65"/>
        <polygon points="0,435 240,295 450,355 660,245 880,345 1110,235 1330,325 1440,285 1440,520 0,520" fill="#0d1523"/>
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

    async function runSporttipCheck() {
      const team = document.getElementById("stTeamInput").value.trim();
      const avoid = document.getElementById("stAvoidInput").value.trim();
      const box = document.getElementById("sporttipResult");
      if (!team) {
        box.innerHTML = '<div class="loader">Bitte zuerst ein Team oder Spiel eingeben.</div>';
        return;
      }
      box.innerHTML = '<div class="loader">Analysiere Partie und erstelle neue Sporttip-Vorschläge...</div>';
      try {
        const res = await fetch(`/api/sporttip-check?team=${encodeURIComponent(team)}&avoid=${encodeURIComponent(avoid)}`);
        const json = await res.json();
        box.innerHTML = `
          <div class="glass-section" style="margin-top:14px;">
            <div class="formatted-text">${formatRichText(json.result)}</div>
          </div>
        `;
      } catch (e) {
        box.innerHTML = '<div class="loader">Fehler beim Erstellen der Sporttip-Vorschläge.</div>';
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
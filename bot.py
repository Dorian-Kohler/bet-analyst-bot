import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
import os
import re
import time
import asyncio
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import requests
import discord
from discord.ext import commands
from dotenv import load_dotenv
from google import genai

# Keys aus .env laden
load_dotenv()
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
API_FOOTBALL_KEY = os.getenv("API_FOOTBALL_KEY")
ODDS_API_KEY = os.getenv("ODDS_API_KEY")

# Schweizer Zeitzone
try:
    SWISS_TZ = ZoneInfo("Europe/Zurich")
except Exception:
    SWISS_TZ = timezone(timedelta(hours=1))

# Gemini Client initialisieren
ai_client = genai.Client(api_key=GEMINI_API_KEY)

# Discord Bot Setup
intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents, help_command=None)

FOOTBALL_HEADERS = {"x-apisports-key": API_FOOTBALL_KEY}
FOOTBALL_BASE = "https://v3.football.api-sports.io"

# Speicher-Cache (10 Minuten, Status wird bei jedem Aufruf zusätzlich live gegen die Uhrzeit geprüft)
API_CACHE = {}
CACHE_TTL_SECONDS = 600
LAST_API_ERROR = ""

# Zuordnung wichtiger Sporttip-Ligen für exakte Quoten-Abfragen
LEAGUE_TO_ODDS_KEY = {
    2: "soccer_uefa_champs_league",
    3: "soccer_uefa_europa_league",
    848: "soccer_uefa_europa_conference_league",
    207: "soccer_switzerland_superleague",
    218: "soccer_austria_bundesliga",
    78: "soccer_germany_bundesliga",
    79: "soccer_germany_bundesliga2",
    80: "soccer_germany_liga3",
    81: "soccer_germany_dfb_pokal",
    39: "soccer_epl",
    40: "soccer_efl_champ",
    41: "soccer_england_league1",
    42: "soccer_england_league2",
    45: "soccer_fa_cup",
    48: "soccer_england_efl_cup",
    140: "soccer_spain_la_liga",
    141: "soccer_spain_segunda_division",
    135: "soccer_italy_serie_a",
    136: "soccer_italy_serie_b",
    61: "soccer_france_ligue_one",
    62: "soccer_france_ligue_two",
    88: "soccer_netherlands_eredivisie",
    94: "soccer_portugal_primeira_liga",
    144: "soccer_belgium_first_div",
    179: "soccer_spl",
    203: "soccer_turkey_super_league",
    197: "soccer_greece_super_league",
    119: "soccer_denmark_superliga",
    113: "soccer_sweden_allsvenskan",
    103: "soccer_norway_eliteserien",
    106: "soccer_poland_ekstraklasa",
    253: "soccer_usa_mls",
    71: "soccer_brazil_campeonato",
    128: "soccer_argentina_primera_division",
}

# Deutsche Ländernamen für Anzeige (Sporttip Deutsch)
COUNTRY_NAME_DE = {
    "Switzerland": "Schweiz",
    "Germany": "Deutschland",
    "Italy": "Italien",
    "Spain": "Spanien",
    "France": "Frankreich",
    "England": "England",
    "Scotland": "Schottland",
    "Austria": "Österreich",
    "Turkey": "Türkei",
    "Belgium": "Belgien",
    "Netherlands": "Niederlande",
    "Portugal": "Portugal",
    "Greece": "Griechenland",
    "Poland": "Polen",
    "Sweden": "Schweden",
    "Norway": "Norwegen",
    "Denmark": "Dänemark",
    "Brazil": "Brasilien",
    "Argentina": "Argentinien",
    "World": "International",
}

# Deutsche Teamnamen (wie auf Sporttip Schweiz angezeigt)
TEAM_NAME_DE = {
    # Schweiz
    "FC Basel 1893": "FC Basel",
    "FC Zurich": "FC Zürich",
    "Grasshoppers": "Grasshopper Club Zürich",
    "Lausanne": "FC Lausanne-Sport",
    "Yverdon Sport": "Yverdon-Sport FC",
    "Stade Lausanne-Ouchy": "FC Stade-Lausanne-Ouchy",
    "Xamax": "Neuchâtel Xamax FCS",
    # Deutschland
    "Bayern Munich": "FC Bayern München",
    "Bayern München": "FC Bayern München",
    "Bayer Leverkusen": "Bayer 04 Leverkusen",
    "Borussia Monchengladbach": "Borussia Mönchengladbach",
    "1. FC Koln": "1. FC Köln",
    "1899 Hoffenheim": "TSG 1899 Hoffenheim",
    "Union Berlin": "1. FC Union Berlin",
    "Werder Bremen": "SV Werder Bremen",
    "1. FC Heidenheim": "1. FC Heidenheim",
    "FC Augsburg": "FC Augsburg",
    "VfL Wolfsburg": "VfL Wolfsburg",
    "VfL Bochum": "VfL Bochum",
    "Hamburger SV": "Hamburger SV",
    "FC Schalke 04": "FC Schalke 04",
    "Hertha Berlin": "Hertha BSC",
    "1. FC Nurnberg": "1. FC Nürnberg",
    "Fortuna Dusseldorf": "Fortuna Düsseldorf",
    "SpVgg Greuther Furth": "SpVgg Greuther Fürth",
    "1. FC Kaiserslautern": "1. FC Kaiserslautern",
    "Preussen Munster": "Preußen Münster",
    # England
    "Arsenal": "FC Arsenal",
    "Liverpool": "FC Liverpool",
    "Chelsea": "FC Chelsea",
    "Tottenham": "Tottenham Hotspur",
    "Newcastle": "Newcastle United",
    "West Ham": "West Ham United",
    "Brighton": "Brighton & Hove Albion",
    "Wolves": "Wolverhampton Wanderers",
    "Leicester": "Leicester City",
    "Ipswich": "Ipswich Town",
    "Southampton": "FC Southampton",
    "Everton": "FC Everton",
    "Fulham": "FC Fulham",
    "Brentford": "FC Brentford",
    "Bournemouth": "AFC Bournemouth",
    "Nottingham Forest": "Nottingham Forest",
    # Italien
    "Inter": "Inter Mailand",
    "AC Milan": "AC Mailand",
    "Juventus": "Juventus Turin",
    "AS Roma": "AS Rom",
    "Napoli": "SSC Neapel",
    "Lazio": "Lazio Rom",
    "Fiorentina": "AC Florenz",
    "Atalanta": "Atalanta Bergamo",
    "Bologna": "FC Bologna",
    "Torino": "FC Turin",
    "Genoa": "FC Genua",
    "Venezia": "FC Venedig",
    "Empoli": "FC Empoli",
    "Parma": "Parma Calcio",
    "Como": "Como 1907",
    "Monza": "AC Monza",
    "Cagliari": "Cagliari Calcio",
    "Lecce": "US Lecce",
    "Udinese": "Udinese Calcio",
    "Verona": "Hellas Verona",
    # Spanien
    "Barcelona": "FC Barcelona",
    "Atletico Madrid": "Atlético Madrid",
    "Sevilla": "FC Sevilla",
    "Valencia": "FC Valencia",
    "Villarreal": "FC Villarreal",
    "Real Betis": "Real Betis Sevilla",
    "Real Sociedad": "Real Sociedad San Sebastián",
    "Athletic Club": "Athletic Bilbao",
    "Celta Vigo": "Celta de Vigo",
    "Getafe": "FC Getafe",
    "Girona": "FC Girona",
    "Mallorca": "RCD Mallorca",
    "Espanyol": "Espanyol Barcelona",
    "Osasuna": "CA Osasuna",
    "Alaves": "Deportivo Alavés",
    "Leganes": "CD Leganés",
    "Valladolid": "Real Valladolid",
    # Frankreich
    "Paris Saint Germain": "Paris Saint-Germain",
    "Marseille": "Olympique Marseille",
    "Lyon": "Olympique Lyon",
    "Monaco": "AS Monaco",
    "Lille": "OSC Lille",
    "Nice": "OGC Nizza",
    "Lens": "RC Lens",
    "Rennes": "Stade Rennes",
    "Strasbourg": "RC Straßburg",
    "Nantes": "FC Nantes",
    "Toulouse": "FC Toulouse",
    "Montpellier": "HSC Montpellier",
    "Reims": "Stade Reims",
    "Stade Brestois 29": "Stade Brest",
    "Saint Etienne": "AS Saint-Étienne",
    # Weitere Top-Klubs Europa
    "Sporting CP": "Sporting Lissabon",
    "Benfica": "Benfica Lissabon",
    "PSV Eindhoven": "PSV Eindhoven",
    "Feyenoord": "Feyenoord Rotterdam",
    "Ajax": "Ajax Amsterdam",
    "AZ Alkmaar": "AZ Alkmaar",
    "Twente": "FC Twente Enschede",
    "Club Brugge KV": "FC Brügge",
    "Union St. Gilloise": "Royale Union Saint-Gilloise",
    "Anderlecht": "RSC Anderlecht",
    "Gent": "KAA Gent",
    "Galatasaray": "Galatasaray Istanbul",
    "Fenerbahce": "Fenerbahçe Istanbul",
    "Besiktas": "Beşiktaş Istanbul",
    "Copenhagen": "FC Kopenhagen",
    "FC Midtjylland": "FC Midtjylland",
    "Malmo FF": "Malmö FF",
    "Bodo/Glimt": "FK Bodø/Glimt",
    "Red Star Belgrade": "Roter Stern Belgrad",
    "Dinamo Zagreb": "Dinamo Zagreb",
    "Sparta Praha": "Sparta Prag",
    "Slavia Praha": "Slavia Prag",
    "Shakhtar Donetsk": "Schachtar Donezk",
    "Dynamo Kyiv": "Dynamo Kiew",
    "Olympiakos Piraeus": "Olympiakos Piräus",
    "PAOK": "PAOK Saloniki",
    "Panathinaikos": "Panathinaikos Athen",
    "Red Bull Salzburg": "FC Red Bull Salzburg",
    "Sturm Graz": "SK Sturm Graz",
    "Rapid Vienna": "SK Rapid Wien",
    "Austria Vienna": "FK Austria Wien",
    "Celtic": "Celtic Glasgow",
    "Rangers": "Glasgow Rangers",
}

# Deutsche Begriffe & Kürzel für Ligen und Länder
FILTER_ALIASES = {
    "cl": "champions league",
    "ucl": "champions league",
    "champions": "champions league",
    "el": "europa league",
    "uel": "europa league",
    "europa": "europa league",
    "ecl": "conference league",
    "conference": "conference league",
    "pl": "premier league",
    "epl": "premier league",
    "buli": "bundesliga",
    "sl": "super league",
    "schweiz": "switzerland",
    "deutschland": "germany",
    "italien": "italy",
    "spanien": "spain",
    "frankreich": "france",
    "england": "england",
    "österreich": "austria",
    "oesterreich": "austria",
    "türkei": "turkey",
    "tuerkei": "turkey",
    "belgien": "belgium",
    "niederlande": "netherlands",
    "holland": "netherlands",
    "portugal": "portugal",
    "schottland": "scotland",
    "griechenland": "greece",
    "polen": "poland",
    "schweden": "sweden",
    "norwegen": "norway",
    "dänemark": "denmark",
    "daenemark": "denmark",
    "brasilien": "brazil",
    "argentinien": "argentina",
}

# Deutsche Suche -> API-Suchbegriff
DE_TO_API_TEAM_SEARCH = {
    "bayern münchen": "Bayern Munich",
    "fc bayern münchen": "Bayern Munich",
    "münchen": "Munich",
    "köln": "Koln",
    "1. fc köln": "Koln",
    "mönchengladbach": "Monchengladbach",
    "nürnberg": "Nurnberg",
    "düsseldorf": "Dusseldorf",
    "fürth": "Furth",
    "zürich": "Zurich",
    "fc zürich": "Zurich",
    "inter mailand": "Inter",
    "ac mailand": "AC Milan",
    "mailand": "Milan",
    "as rom": "AS Roma",
    "rom": "Roma",
    "ssc neapel": "Napoli",
    "neapel": "Napoli",
    "lazio rom": "Lazio",
    "ac florenz": "Fiorentina",
    "florenz": "Fiorentina",
    "fc venedig": "Venezia",
    "venedig": "Venezia",
    "fc genua": "Genoa",
    "fc sevilla": "Sevilla",
    "fc valencia": "Valencia",
    "fc arsenal": "Arsenal",
    "fc liverpool": "Liverpool",
    "fc chelsea": "Chelsea",
    "sporting lissabon": "Sporting CP",
    "benfica lissabon": "Benfica",
    "lissabon": "Lisbon",
    "fc brügge": "Club Brugge",
    "brügge": "Brugge",
    "fc kopenhagen": "Copenhagen",
    "kopenhagen": "Copenhagen",
    "sparta prag": "Sparta Praha",
    "slavia prag": "Slavia Praha",
    "roter stern belgrad": "Red Star Belgrade",
    "schachtar donezk": "Shakhtar Donetsk",
    "dynamo kiew": "Dynamo Kyiv",
    "rapid wien": "Rapid Vienna",
    "austria wien": "Austria Vienna",
    "nizza": "Nice",
    "straßburg": "Strasbourg",
}

MARKET_FOCUS_KEYWORDS = {
    "tore", "tor", "over", "under", "over/under", "btts", "torwette", "torwetten"
}

NATURAL_FILLER_WORDS = {
    "von", "vom", "spielen", "spiele", "spiel", "welche", "die", "der", "das",
    "um", "beginnen", "starten", "anpfiff", "anstoss", "für", "fuer", "nur",
    "mit", "bitte", "mir", "eine", "einen", "ein", "kombi", "wette", "wetten",
    "aus", "in", "im", "am", "den", "dem", "und"
}

EXCLUDED_LEAGUE_KEYWORDS = (
    "youth", "junior", "junioren", "primavera", "espoirs", "academy",
    "reserve", "oberliga", "regionalliga", "amateur", "non league",
    "eccellenza", "tercera", "nacional b", "state", "regional",
    "women", "frauen", "femenina", "femminile", "féminine", "feminino",
    "vrouwen", "ladies", "damallsvenskan", "kvindeliga", "nadeshiko",
    "we league", "nwsl", "wsl", "shebelieves", "arnold clark", "pinatar"
)


def is_upcoming_match(fixture_item: dict, buffer_seconds: int = 120) -> bool:
    """
    Strikte Prüfung: Lässt NUR Spiele durch, die NOCH NICHT begonnen haben (Status 'NS')
    und deren Anstosszeit in Schweizer Zeit wirklich in der Zukunft liegt.
    """
    if not fixture_item:
        return False

    fix = fixture_item.get("fixture", {})
    status_short = (fix.get("status", {}).get("short") or "").upper()
    if status_short != "NS":
        return False

    ts = fix.get("timestamp") or 0
    now_ts = int(time.time())
    if ts <= now_ts + buffer_seconds:
        return False

    match_date_ch = datetime.fromtimestamp(ts, tz=SWISS_TZ).date()
    today_date_ch = datetime.now(SWISS_TZ).date()
    if match_date_ch < today_date_ch:
        return False

    return True


def is_upcoming_odds_game(odds_game: dict, buffer_seconds: int = 120) -> bool:
    """Prüft beim Quoten-Feed, ob das Spiel wirklich noch nicht angepfiffen wurde."""
    commence_str = odds_game.get("commence_time", "")
    if not commence_str:
        return False
    try:
        dt = datetime.fromisoformat(commence_str.replace("Z", "+00:00"))
        return int(dt.timestamp()) > int(time.time()) + buffer_seconds
    except Exception:
        return False


def to_german_team_name(raw_name: str) -> str:
    if not raw_name:
        return ""
    cleaned = raw_name.strip()
    if cleaned in TEAM_NAME_DE:
        return TEAM_NAME_DE[cleaned]
    for en_key, de_val in TEAM_NAME_DE.items():
        if cleaned.lower() == en_key.lower():
            return de_val
    return cleaned


def to_german_country_name(raw_country: str) -> str:
    if not raw_country:
        return ""
    return COUNTRY_NAME_DE.get(raw_country.strip(), raw_country.strip())


def normalize_filter_term(raw_filter: str) -> str:
    if not raw_filter:
        return ""
    q = raw_filter.lower().strip()
    return FILTER_ALIASES.get(q, q)


def parse_kombi_query(query: str) -> tuple[int, str | None, bool, dict | None]:
    if not query:
        return 3, None, False, None

    text = query.strip()
    time_filter = None

    # 1. "ab 18 uhr" / "ab 18:30"
    m_from = re.search(r"\bab\s+(\d{1,2})(?::(\d{2}))?(?:\s*uhr)?\b", text, flags=re.IGNORECASE)
    if m_from:
        h = int(m_from.group(1))
        mins = int(m_from.group(2)) if m_from.group(2) else 0
        if 0 <= h <= 23 and 0 <= mins <= 59:
            time_filter = {
                "mode": "from",
                "hour": h,
                "minute": mins,
                "label": f"ab {h:02d}:{mins:02d} Uhr"
            }
            text = (text[:m_from.start()] + " " + text[m_from.end():]).strip()

    # 2. Exakte Zeit mit Doppelpunkt: "um 12:30" / "15:30" / "12:00 Uhr"
    if not time_filter:
        m_exact = re.search(r"(?:\bum\s+)?\b(\d{1,2}):(\d{2})(?:\s*uhr)?\b", text, flags=re.IGNORECASE)
        if m_exact:
            h = int(m_exact.group(1))
            mins = int(m_exact.group(2))
            if 0 <= h <= 23 and 0 <= mins <= 59:
                mode = "hour" if mins == 0 else "exact"
                time_filter = {
                    "mode": mode,
                    "hour": h,
                    "minute": mins,
                    "label": f"{h:02d}:{mins:02d} Uhr"
                }
                text = (text[:m_exact.start()] + " " + text[m_exact.end():]).strip()

    # 3. Stundenangabe mit "Uhr": "um 12 uhr" / "12 uhr"
    if not time_filter:
        m_hour = re.search(r"(?:\bum\s+)?\b(\d{1,2})\s*uhr\b", text, flags=re.IGNORECASE)
        if m_hour:
            h = int(m_hour.group(1))
            if 0 <= h <= 23:
                time_filter = {
                    "mode": "hour",
                    "hour": h,
                    "minute": None,
                    "label": f"{h:02d}:00 Uhr"
                }
                text = (text[:m_hour.start()] + " " + text[m_hour.end():]).strip()

    tokens = [t.strip(",.?!") for t in text.split() if t.strip(",.?!")]
    anzahl = None
    goals_only = False
    remaining_tokens = []

    for tok in tokens:
        low = tok.lower()
        if anzahl is None and tok.isdigit():
            anzahl = int(tok)
        elif low in MARKET_FOCUS_KEYWORDS:
            goals_only = True
        elif low in NATURAL_FILLER_WORDS:
            continue
        else:
            remaining_tokens.append(tok)

    if anzahl is None:
        anzahl = 4 if (time_filter or remaining_tokens) else 3

    league_filter = " ".join(remaining_tokens).strip() if remaining_tokens else None
    return anzahl, league_filter, goals_only, time_filter


def matches_time_filter(timestamp: int, time_filter: dict) -> bool:
    if not time_filter:
        return True
    dt = datetime.fromtimestamp(timestamp, tz=SWISS_TZ)
    mode = time_filter["mode"]
    target_h = time_filter["hour"]
    target_m = time_filter.get("minute")

    if mode == "hour":
        return dt.hour == target_h
    if mode == "exact":
        return dt.hour == target_h and dt.minute == target_m
    if mode == "from":
        return (dt.hour, dt.minute) >= (target_h, target_m or 0)
    return True


def is_mens_senior_match(league_name: str, home_team: str = "", away_team: str = "") -> bool:
    league_l = league_name.lower()
    home_l = home_team.lower().strip()
    away_l = away_team.lower().strip()
    combined = f"{league_l} {home_l} {away_l}"

    if any(kw in combined for kw in EXCLUDED_LEAGUE_KEYWORDS):
        return False

    if re.search(r"\b(u-?\d{2}|under\s?\d{2}|sub-?\d{2})\b", combined):
        return False

    if re.search(r"(\(w\)|\bw)$", home_l) or re.search(r"(\(w\)|\bw)$", away_l):
        return False

    if re.search(r"\b(ii|b|reserves|next gen)$", home_l) or re.search(r"\b(ii|b|reserves|next gen)$", away_l):
        return False
    if home_l.startswith("jong ") or away_l.startswith("jong "):
        return False

    return True


def cached_get(url: str, headers: dict = None, params: dict = None):
    """Führt GET-Requests mit 10-Minuten-Cache aus, ohne API-Fehler zu cachen."""
    global LAST_API_ERROR
    param_key = tuple(sorted((params or {}).items()))
    cache_key = (url, param_key)
    now = time.time()

    if cache_key in API_CACHE:
        ts, data = API_CACHE[cache_key]
        if now - ts < CACHE_TTL_SECONDS:
            return data

    req_headers = {"User-Agent": "BetAnalystBot/1.0", "Connection": "close"}
    if headers:
        req_headers.update(headers)

    for attempt in range(3):
        try:
            response = requests.get(url, headers=req_headers, params=params, timeout=15)
            data = response.json()

            if isinstance(data, dict) and data.get("errors"):
                LAST_API_ERROR = str(data["errors"])
                print("API-Hinweis:", LAST_API_ERROR)
                return data

            LAST_API_ERROR = ""
            if isinstance(data, list) or (isinstance(data, dict) and data.get("response")):
                API_CACHE[cache_key] = (now, data)
            return data
        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as e:
            if attempt < 2:
                time.sleep(1.5)
                continue
            LAST_API_ERROR = f"Netzwerk-Timeout: {e}"
            return {}
        except Exception as e:
            LAST_API_ERROR = f"API-Fehler: {e}"
            return {}


def safe_field_text(text: str, max_len: int = 1015) -> str:
    if len(text) <= max_len:
        return text
    cut = text[:max_len]
    last_nl = cut.rfind("\n")
    if last_nl > 450:
        return cut[:last_nl].strip() + "\n…"
    return cut.strip() + "…"


def split_text_chunks(text: str, max_len: int = 3800) -> list[str]:
    if len(text) <= max_len:
        return [text]

    chunks = []
    current = ""
    for line in text.split("\n"):
        if len(current) + len(line) + 1 > max_len:
            if current.strip():
                chunks.append(current.strip())
            current = line + "\n"
        else:
            current += line + "\n"
    if current.strip():
        chunks.append(current.strip())
    return chunks


def format_swiss_time(timestamp: int, include_date: bool = False) -> str:
    dt = datetime.fromtimestamp(timestamp, tz=SWISS_TZ)
    return dt.strftime("%d.%m. %H:%M") if include_date else dt.strftime("%H:%M")


def get_fixtures_by_date(date_str: str):
    """Holt Spiele für ein Datum in Schweizer Zeitzone (Europe/Zurich)."""
    res = cached_get(
        f"{FOOTBALL_BASE}/fixtures",
        headers=FOOTBALL_HEADERS,
        params={"date": date_str, "timezone": "Europe/Zurich"}
    )
    return res.get("response", []) if isinstance(res, dict) else []


def fetch_today_matches(filter_query: str = None) -> list[str]:
    today_dt = datetime.now(SWISS_TZ)
    today_str = today_dt.strftime("%Y-%m-%d")
    fixtures = get_fixtures_by_date(today_str)
    search_term = normalize_filter_term(filter_query)

    grouped = {}
    for item in fixtures:
        if not is_upcoming_match(item):
            continue

        ts = item["fixture"]["timestamp"]
        if datetime.fromtimestamp(ts, tz=SWISS_TZ).date() != today_dt.date():
            continue

        raw_country = item["league"]["country"]
        league_name = item["league"]["name"]
        raw_home = item["teams"]["home"]["name"]
        raw_away = item["teams"]["away"]["name"]

        if not is_mens_senior_match(f"{raw_country} {league_name}", raw_home, raw_away):
            continue

        de_country = to_german_country_name(raw_country)
        de_home = to_german_team_name(raw_home)
        de_away = to_german_team_name(raw_away)
        full_title_de = f"{de_country} – {league_name}"
        searchable_blob = f"{raw_country} {de_country} {league_name} {raw_home} {de_home} {raw_away} {de_away}".lower()

        if search_term and search_term not in searchable_blob:
            continue

        kickoff = format_swiss_time(ts, include_date=False)
        grouped.setdefault(full_title_de, []).append((ts, f"• **{kickoff}** | {de_home} vs. {de_away}"))

    if not grouped:
        return []

    chunks = []
    current_chunk = ""
    for league_header in sorted(grouped.keys()):
        games = sorted(grouped[league_header], key=lambda x: x[0])
        block = f"\n**🏆 {league_header}**\n" + "\n".join(g[1] for g in games) + "\n"

        if len(current_chunk) + len(block) > 3600:
            if current_chunk:
                chunks.append(current_chunk.strip())
            current_chunk = block
        else:
            current_chunk += block

    if current_chunk.strip():
        chunks.append(current_chunk.strip())

    return chunks


def find_fixture_for_team(team_query: str):
    query_lower = team_query.lower().strip()
    api_mapped = DE_TO_API_TEAM_SEARCH.get(query_lower, "").lower()
    search_variants = {query_lower}
    if api_mapped:
        search_variants.add(api_mapped)

    # 1. Heute & morgen direkt durchsuchen – STRICT nur bevorstehende Spiele (NS & in der Zukunft)
    for day_offset in [0, 1]:
        check_date = (datetime.now(SWISS_TZ) + timedelta(days=day_offset)).strftime("%Y-%m-%d")
        fixtures = get_fixtures_by_date(check_date)
        matching_upcoming = []
        for item in fixtures:
            if not is_upcoming_match(item):
                continue

            league_name = item["league"]["name"]
            raw_home = item["teams"]["home"]["name"]
            raw_away = item["teams"]["away"]["name"]

            if not is_mens_senior_match(league_name, raw_home, raw_away):
                continue

            de_home = to_german_team_name(raw_home).lower()
            de_away = to_german_team_name(raw_away).lower()
            raw_h_l = raw_home.lower()
            raw_a_l = raw_away.lower()

            if any(v in raw_h_l or v in raw_a_l or v in de_home or v in de_away for v in search_variants):
                matching_upcoming.append(item)

        if matching_upcoming:
            matching_upcoming.sort(key=lambda x: x["fixture"]["timestamp"])
            return matching_upcoming[0], None

    # 2. Team-ID suchen und nächstes offenes Spiel (Status NS & Timestamp in Zukunft) holen
    queries_to_try = []
    if api_mapped:
        queries_to_try.append(DE_TO_API_TEAM_SEARCH[query_lower])
    queries_to_try.append(team_query.strip())

    ascii_fallback = (
        team_query.strip()
        .replace("ü", "u").replace("Ü", "U")
        .replace("ö", "o").replace("Ö", "O")
        .replace("ä", "a").replace("Ä", "A")
        .replace("ß", "ss")
    )
    if ascii_fallback not in queries_to_try:
        queries_to_try.append(ascii_fallback)

    teams = []
    for q_try in queries_to_try:
        team_res = cached_get(
            f"{FOOTBALL_BASE}/teams",
            headers=FOOTBALL_HEADERS,
            params={"search": q_try}
        )
        teams = team_res.get("response", []) if isinstance(team_res, dict) else []
        if teams:
            break

    if not teams:
        if LAST_API_ERROR:
            return None, f"⚠️ **API-Football Meldung:** `{LAST_API_ERROR}`\n*(Nutze `!limit` für deinen aktuellen Verbrauch.)*"
        return None, f"Kein Team gefunden für **{team_query}**."

    current_year = datetime.now().year
    seasons_to_try = [current_year, current_year - 1]

    for t in teams[:5]:
        t_name = t["team"]["name"]
        if not is_mens_senior_match("", t_name, ""):
            continue

        team_id = t["team"]["id"]
        for season in seasons_to_try:
            fix_res = cached_get(
                f"{FOOTBALL_BASE}/fixtures",
                headers=FOOTBALL_HEADERS,
                params={"team": team_id, "season": season, "status": "NS", "timezone": "Europe/Zurich"}
            )
            resp_list = fix_res.get("response", []) if isinstance(fix_res, dict) else []
            upcoming = [
                f for f in resp_list
                if is_upcoming_match(f)
                and is_mens_senior_match(
                    f["league"]["name"],
                    f["teams"]["home"]["name"],
                    f["teams"]["away"]["name"]
                )
            ]
            if upcoming:
                upcoming.sort(key=lambda x: x["fixture"]["timestamp"])
                return upcoming[0], None

    if LAST_API_ERROR:
        return None, f"⚠️ **API-Football Meldung:** `{LAST_API_ERROR}`\n*(Nutze `!limit` für deinen aktuellen Verbrauch.)*"
    return None, f"Kein bevorstehendes Männer-Spiel für **{to_german_team_name(teams[0]['team']['name'])}** gefunden."


def extract_team_summary(team_obj: dict, side: str) -> str:
    if not team_obj:
        return "Keine detaillierten Teamdaten verfügbar."

    last_5 = team_obj.get("last_5", {})
    l5_goals = last_5.get("goals", {})
    league = team_obj.get("league", {})
    fixtures = league.get("fixtures", {})
    goals_for = league.get("goals", {}).get("for", {})
    goals_against = league.get("goals", {}).get("against", {})
    clean_sheet = league.get("clean_sheet", {})
    failed_score = league.get("failed_to_score", {})

    form_str = (league.get("form") or "")[-6:]

    return (
        f"Letzte Spiele (Form): {form_str or 'k.A.'} | "
        f"Last-5 Form-Index: {last_5.get('form', 'k.A.')}, Angriff: {last_5.get('att', 'k.A.')}, Abwehr: {last_5.get('def', 'k.A.')} | "
        f"Last-5 Tore: {l5_goals.get('for', {}).get('total', '?')} erzielt / {l5_goals.get('against', {}).get('total', '?')} kassiert | "
        f"Saison-Bilanz ({side}): {fixtures.get('wins', {}).get(side, '?')}S - {fixtures.get('draws', {}).get(side, '?')}U - {fixtures.get('loses', {}).get(side, '?')}N "
        f"(Gesamt: {fixtures.get('wins', {}).get('total', '?')}S-{fixtures.get('draws', {}).get('total', '?')}U-{fixtures.get('loses', {}).get('total', '?')}N) | "
        f"Tore/Spiel ({side}): {goals_for.get('average', {}).get(side, '?')} erzielt, {goals_against.get('average', {}).get(side, '?')} kassiert | "
        f"Zu-Null-Spiele: {clean_sheet.get('total', '?')} | Ohne eigenen Treffer: {failed_score.get('total', '?')}"
    )


def _fetch_players_for_season(team_id: int, season: int) -> list:
    items = []
    for page in [1, 2]:
        res = cached_get(
            f"{FOOTBALL_BASE}/players",
            headers=FOOTBALL_HEADERS,
            params={"team": team_id, "season": season, "page": page}
        )
        if not isinstance(res, dict):
            break
        items.extend(res.get("response", []))
        paging = res.get("paging", {})
        if page >= (paging.get("total") or 1):
            break
    return items


def get_player_goal_and_assist_profiles(team_id: int, season: int, injured_names: set) -> dict:
    all_items = _fetch_players_for_season(team_id, season)
    used_season = season

    if len(all_items) < 5:
        prev_items = _fetch_players_for_season(team_id, season - 1)
        if len(prev_items) > len(all_items):
            all_items = prev_items
            used_season = season - 1

    scorers = []
    assisters = []
    seen_names = set()

    pos_de_map = {
        "Attacker": "Stürmer",
        "Midfielder": "Mittelfeld",
        "Defender": "Abwehr",
        "Goalkeeper": "Torhüter",
    }

    for item in all_items:
        p = item.get("player", {})
        name = (p.get("name") or "").strip()
        if not name or name.lower() in injured_names or name.lower() in seen_names:
            continue

        stats_list = item.get("statistics", [])
        if not stats_list:
            continue

        games = 0
        lineups = 0
        minutes = 0
        goals = 0
        assists = 0
        shots_total = 0
        shots_on = 0
        key_passes = 0
        pen_scored = 0
        ratings = []
        position = "Midfielder"

        for st in stats_list:
            pos = st.get("games", {}).get("position")
            if pos:
                position = pos
            g = st.get("games", {}).get("appearences") or 0
            if g == 0:
                continue
            games += g
            lineups += st.get("games", {}).get("lineups") or 0
            minutes += st.get("games", {}).get("minutes") or 0
            goals += st.get("goals", {}).get("total") or 0
            assists += st.get("goals", {}).get("assists") or 0
            shots_total += st.get("shots", {}).get("total") or 0
            shots_on += st.get("shots", {}).get("on") or 0
            key_passes += st.get("passes", {}).get("key") or 0
            pen_scored += st.get("penalty", {}).get("scored") or 0
            r_raw = st.get("games", {}).get("rating")
            if r_raw:
                try:
                    ratings.append(float(r_raw))
                except ValueError:
                    pass

        if position == "Goalkeeper" and goals == 0 and assists == 0:
            continue

        if games == 0:
            continue

        seen_names.add(name.lower())
        pos_de = pos_de_map.get(position, position)
        eff_minutes = max(minutes, games * 45)
        start_rate = round((lineups / games) * 100)
        avg_rating = round(sum(ratings) / len(ratings), 2) if ratings else 0.0

        pos_goal_bonus = 8.0 if position == "Attacker" else (3.0 if position == "Midfielder" else 0.0)
        pos_assist_bonus = 6.0 if position in ("Midfielder", "Attacker") else 1.0

        goals_per_90 = round((goals / eff_minutes) * 90, 2)
        shots_on_pg = round(shots_on / games, 2)
        shots_tot_pg = round(shots_total / games, 2)
        min_per_goal = round(eff_minutes / goals) if goals > 0 else 999

        goal_score = (
            (goals_per_90 * 48)
            + (shots_on_pg * 14)
            + (shots_tot_pg * 4)
            + (start_rate * 0.14)
            + (pen_scored * 4)
            + pos_goal_bonus
        )

        if start_rate >= 65 and (goals_per_90 >= 0.45 or (goals >= 3 and shots_on_pg >= 0.9)):
            g_safety = "🟢 Eher sicher"
            g_prob = min(64, max(45, round(goal_score)))
        elif start_rate >= 45 and (goals >= 1 or shots_on_pg >= 0.6 or position == "Attacker"):
            g_safety = "🟡 Mittel"
            g_prob = min(44, max(27, round(goal_score)))
        else:
            g_safety = "🔴 Eher unsicher"
            g_prob = min(26, max(12, round(goal_score)))

        season_tag = f" [Saison {used_season}]" if used_season != season else ""
        pen_info = f", {pen_scored} Elfmeter" if pen_scored > 0 else ""
        rating_info = f", Note {avg_rating}" if avg_rating > 0 else ""
        goal_freq_txt = f"alle {min_per_goal} Min. ein Tor" if goals > 0 else "noch ohne Saisontor"

        scorers.append({
            "score": goal_score,
            "text": (
                f"{name} ({pos_de}) [{g_safety} | ~{g_prob}%]: {goals} Tore in {games} Sp. "
                f"({lineups}x Startelf = {start_rate}%, {goal_freq_txt}, "
                f"{shots_on_pg} Torschüsse aufs Tor/Sp.{pen_info}{rating_info}){season_tag}"
            )
        })

        assists_per_90 = round((assists / eff_minutes) * 90, 2)
        key_passes_pg = round(key_passes / games, 2)
        min_per_assist = round(eff_minutes / assists) if assists > 0 else 999

        assist_score = (
            (assists_per_90 * 52)
            + (key_passes_pg * 10)
            + (start_rate * 0.12)
            + pos_assist_bonus
        )

        if start_rate >= 65 and (assists_per_90 >= 0.30 or (assists >= 2 and key_passes_pg >= 1.3)):
            a_safety = "🟢 Eher sicher"
            a_prob = min(48, max(35, round(assist_score)))
        elif start_rate >= 45 and (assists >= 1 or key_passes_pg >= 0.8 or position in ("Midfielder", "Attacker")):
            a_safety = "🟡 Mittel"
            a_prob = min(34, max(20, round(assist_score)))
        else:
            a_safety = "🔴 Eher unsicher"
            a_prob = min(19, max(10, round(assist_score)))

        assist_freq_txt = f"alle {min_per_assist} Min. ein Assist" if assists > 0 else "noch ohne Saison-Assist"
        assisters.append({
            "score": assist_score,
            "text": (
                f"{name} ({pos_de}) [{a_safety} | ~{a_prob}%]: {assists} Vorlagen in {games} Sp. "
                f"({lineups}x Startelf = {start_rate}%, {assist_freq_txt}, "
                f"{key_passes_pg} Schlüsselpässe/Sp.{rating_info}){season_tag}"
            )
        })

    if len(scorers) < 3 or len(assisters) < 3:
        squad_res = cached_get(
            f"{FOOTBALL_BASE}/players/squads",
            headers=FOOTBALL_HEADERS,
            params={"team": team_id}
        )
        squad_list = squad_res.get("response", []) if isinstance(squad_res, dict) else []
        squad_players = squad_list[0].get("players", []) if squad_list else []

        pos_order = {"Attacker": 0, "Midfielder": 1, "Defender": 2, "Goalkeeper": 3}
        squad_players.sort(key=lambda x: pos_order.get(x.get("position") or "Midfielder", 2))

        for sp in squad_players:
            s_name = (sp.get("name") or "").strip()
            s_pos = sp.get("position") or "Midfielder"
            if not s_name or s_pos == "Goalkeeper" or s_name.lower() in injured_names or s_name.lower() in seen_names:
                continue
            seen_names.add(s_name.lower())
            s_pos_de = pos_de_map.get(s_pos, s_pos)

            if len(scorers) < 3:
                scorers.append({
                    "score": 15.0 if s_pos == "Attacker" else 10.0,
                    "text": f"{s_name} ({s_pos_de}) [🔴 Eher unsicher | ~22%]: Aktiver Kader-Offensivspieler"
                })
            if len(assisters) < 3:
                assisters.append({
                    "score": 14.0 if s_pos in ("Midfielder", "Attacker") else 9.0,
                    "text": f"{s_name} ({s_pos_de}) [🔴 Eher unsicher | ~18%]: Aktiver Kader-Spielmacher"
                })
            if len(scorers) >= 3 and len(assisters) >= 3:
                break

    scorers.sort(key=lambda x: x["score"], reverse=True)
    assisters.sort(key=lambda x: x["score"], reverse=True)

    return {
        "scorers": [s["text"] for s in scorers[:4]],
        "assisters": [a["text"] for a in assisters[:4]]
    }


def fetch_odds_for_sport(sport_key: str, markets: str = "h2h,totals") -> list:
    """Holt nur zukünftige Quoten (commenceTimeFrom = jetzt UTC) und filtert laufende/beendete Spiele aus."""
    now_utc_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    res = cached_get(
        f"https://api.the-odds-api.com/v4/sports/{sport_key}/odds",
        params={
            "apiKey": ODDS_API_KEY,
            "regions": "eu",
            "markets": markets,
            "oddsFormat": "decimal",
            "commenceTimeFrom": now_utc_iso
        }
    )
    if not isinstance(res, list):
        return []
    return [g for g in res if is_upcoming_odds_game(g)]


def run_gemini(prompt: str) -> str:
    models_to_try = ["gemini-3.5-flash-lite", "gemini-3.5-flash"]
    last_error = ""

    for model_name in models_to_try:
        for _ in range(2):
            try:
                response = ai_client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                )
                return response.text.strip()
            except Exception as e:
                last_error = str(e)
                if "503" in last_error or "UNAVAILABLE" in last_error:
                    time.sleep(2)
                    continue
                break

    return f"⚠️ KI-Server gerade ausgelastet. Bitte in 10 Sekunden nochmal testen.\n*(Details: {last_error[:100]})*"


def fetch_match_data(team_query: str):
    fixture, error = find_fixture_for_team(team_query)
    if error:
        return None, error

    if not is_upcoming_match(fixture):
        return None, f"Für **{team_query}** steht aktuell kein bevorstehendes Spiel an (das letzte Spiel läuft bereits oder ist beendet)."

    fixture_id = fixture["fixture"]["id"]
    league_id = fixture["league"]["id"]
    season = fixture["league"]["season"]
    home_id = fixture["teams"]["home"]["id"]
    away_id = fixture["teams"]["away"]["id"]

    raw_home_team = fixture["teams"]["home"]["name"]
    raw_away_team = fixture["teams"]["away"]["name"]
    home_team = to_german_team_name(raw_home_team)
    away_team = to_german_team_name(raw_away_team)

    kickoff = format_swiss_time(fixture["fixture"]["timestamp"], include_date=True) + " Uhr"
    de_country = to_german_country_name(fixture["league"]["country"])
    league_name = f"{de_country} – {fixture['league']['name']}"

    pred_res = cached_get(
        f"{FOOTBALL_BASE}/predictions",
        headers=FOOTBALL_HEADERS,
        params={"fixture": fixture_id}
    )
    pred_list = pred_res.get("response", []) if isinstance(pred_res, dict) else []
    pred_data = pred_list[0] if pred_list else {}

    teams_node = pred_data.get("teams", {})
    home_summary = extract_team_summary(teams_node.get("home", {}), "home")
    away_summary = extract_team_summary(teams_node.get("away", {}), "away")

    h2h_list = []
    for m in pred_data.get("h2h", [])[:4]:
        d = m.get("fixture", {}).get("date", "")[:10]
        h_name = to_german_team_name(m.get("teams", {}).get("home", {}).get("name", ""))
        a_name = to_german_team_name(m.get("teams", {}).get("away", {}).get("name", ""))
        g_h = m.get("goals", {}).get("home", "?")
        g_a = m.get("goals", {}).get("away", "?")
        h2h_list.append(f"{d}: {h_name} {g_h}:{g_a} {a_name}")

    inj_res = cached_get(
        f"{FOOTBALL_BASE}/injuries",
        headers=FOOTBALL_HEADERS,
        params={"fixture": fixture_id}
    )
    injuries = []
    injured_names = set()
    inj_list = inj_res.get("response", []) if isinstance(inj_res, dict) else []
    for i in inj_list[:10]:
        p_name = i["player"]["name"]
        injured_names.add(p_name.lower())
        t_de = to_german_team_name(i["team"]["name"])
        injuries.append(f"{p_name} ({t_de}: {i['player']['reason']})")

    home_players = get_player_goal_and_assist_profiles(home_id, season, injured_names)
    away_players = get_player_goal_and_assist_profiles(away_id, season, injured_names)

    sport_key = LEAGUE_TO_ODDS_KEY.get(league_id, "upcoming")
    odds_res = fetch_odds_for_sport(sport_key, "h2h,totals")

    best_odds = {"1": 0.0, "X": 0.0, "2": 0.0}
    totals_odds = {"line": 2.5, "over": 0.0, "under": 0.0}
    home_keyword = raw_home_team.split()[0].lower()
    away_keyword = raw_away_team.split()[0].lower()

    for game in odds_res:
        g_home = game.get("home_team", "").lower()
        g_away = game.get("away_team", "").lower()
        if home_keyword in g_home or away_keyword in g_away:
            for bookie in game.get("bookmakers", []):
                for market in bookie.get("markets", []):
                    if market["key"] == "h2h":
                        for outcome in market["outcomes"]:
                            name = outcome["name"].lower()
                            price = float(outcome["price"])
                            if name == "draw":
                                best_odds["X"] = max(best_odds["X"], price)
                            elif home_keyword in name:
                                best_odds["1"] = max(best_odds["1"], price)
                            elif away_keyword in name:
                                best_odds["2"] = max(best_odds["2"], price)
                    elif market["key"] == "totals":
                        for outcome in market["outcomes"]:
                            point = outcome.get("point", 2.5)
                            price = float(outcome["price"])
                            if outcome["name"].lower() == "over":
                                totals_odds["line"] = point
                                totals_odds["over"] = max(totals_odds["over"], price)
                            elif outcome["name"].lower() == "under":
                                totals_odds["under"] = max(totals_odds["under"], price)
            break

    payload = {
        "match": f"{home_team} vs. {away_team}",
        "home_team": home_team,
        "away_team": away_team,
        "league": league_name,
        "kickoff": kickoff,
        "home_summary": home_summary,
        "away_summary": away_summary,
        "h2h": h2h_list,
        "comparison": pred_data.get("comparison", {}),
        "api_advice": pred_data.get("predictions", {}).get("advice", "Keine"),
        "injuries": injuries,
        "home_scorers": home_players["scorers"],
        "home_assisters": home_players["assisters"],
        "away_scorers": away_players["scorers"],
        "away_assisters": away_players["assisters"],
        "best_odds": best_odds,
        "totals_odds": totals_odds
    }
    return payload, None


def generate_ai_analysis(data: dict) -> tuple[str, str, str, str]:
    prompt = f"""
Du bist der weltbeste, kompromissloseste Sportwetten-Kritiker und Syndikats-Analyst für **Sporttip (Swisslos, Deutschschweiz)**.
Du kennst JEDEN einzelnen Wettmarkt auf Sporttip auswendig und nennst sowohl die **deutschen Sporttip-Teamnamen** als auch die **exakten deutschen Sporttip-Marktbezeichnungen**!

Spiel: {data['match']} ({data['league']})
Team 1 (Heim): {data['home_team']}
Team 2 (Gast): {data['away_team']}
Anstoss: {data['kickoff']}
Beste Markt-Quoten (1 / X / 2): {data['best_odds']} (0.0 = noch keine Quote verfügbar)
Over/Under Tore Quoten: {data['totals_odds']}

DATEN TEAM 1 ({data['home_team']}):
{data['home_summary']}
Tor-Kandidaten {data['home_team']} (fitt): {data['home_scorers']}
Vorlagen-Kandidaten {data['home_team']} (fitt): {data['home_assisters']}

DATEN TEAM 2 ({data['away_team']}):
{data['away_summary']}
Tor-Kandidaten {data['away_team']} (fitt): {data['away_scorers']}
Vorlagen-Kandidaten {data['away_team']} (fitt): {data['away_assisters']}

DIREKTVERGLEICH (H2H): {data['h2h'] if data['h2h'] else 'Keine aktuellen Duelle'}
STATISTIK-VERGLEICH: {data['comparison']}
API-TENDENZ: {data['api_advice']}
VERLETZUNGEN / AUSFÄLLE: {data['injuries'] if data['injuries'] else 'Keine gemeldet'}

EXAKTE DEUTSCHE SPORTTIP-MÄRKTE (SWISSLOS):
Wähle aus ALL diesen echten Sporttip-Märkten die jeweils besten für dieses Spiel aus und benutze exakt diese Sporttip-Namen:
- **Haupt- & Absicherungsmärkte:** `Endergebnis` (1/X/2), `Endergebnis - Vorzeitige Auszahlung (2up)`, `Doppelte Chance` (1X/X2/12), `2-Weg (bei Unentschieden Einsatz zurück)`, `Handicap` / `2-Weg Handicap` / `Asiatisches Handicap`
- **Tore & Beide Teams:** `Over/Under Tore` (Over/Under 1.5, 2.5, 3.5), `Over/Under Asiatisch`, `Erzielen beide Teams ein Tor?` (Ja/Nein), `Beide Teams erzielen ein Tor + Over/Under 2.5`, `Team 1 - Over/Under Tore` ({data['home_team']}), `Team 2 - Over/Under Tore` ({data['away_team']}), `Toranzahl (0-1, 2-3, 4-5, 6+)`
- **Kombi-Märkte (1-X-2 / Doppelte Chance + Tore):** `1-X-2 und Over/Under 1.5`, `1-X-2 und Over/Under 2.5`, `1-X-2 und Over/Under 3.5`, `1-X-2 und beide Teams erzielen ein Tor`, `Doppelte Chance und Over/Under 1.5`, `Doppelte Chance und Over/Under 2.5`, `Doppelte Chance und beide Teams erzielen ein Tor`
- **Zu-Null & Halbzeit-Märkte:** `Team 1 ohne Gegentor`, `Team 2 ohne Gegentor`, `Gewinnt Team 1 zu Null?`, `Gewinnt Team 2 zu Null?`, `Gewinnt Team 1 mindestens eine Halbzeit?`, `Gewinnt Team 2 mindestens eine Halbzeit?`, `Gewinnt Team 1 beide Halbzeiten?`, `Wer gewinnt die 1. Halbzeit?`, `1. Halbzeit - Over/Under Tore`, `1. Halbzeit - Doppelte Chance`, `2. Halbzeit - Over/Under Tore`, `Wer erzielt das 1. Tor?`
- **Spieler-Märkte auf Sporttip:** `Spieler erzielt ein Tor` (bzw. `Spieler Tore`) und `Spieler Torvorlagen`
*(Hinweis: KEINE Eckbälle und KEINE Karten vorschlagen – diese gibt es nicht!)*

WICHTIGE SPRACHREGEL:
- Verwende ausschliesslich die **deutschen Teamnamen** (z. B. *{data['home_team']}* und *{data['away_team']}* – niemals englische Namen wie "Bayern Munich", "Inter", "Napoli" oder "Sevilla").

Antworte in VIER klar getrennten Blöcken, getrennt durch exakt diese Trennlinien:
===WETTSCHEIN===
===TORE_SPIELER===
===VORLAGEN_SPIELER===

Block 1 (Gnadenloser Kritiker-Check & Quoten-Analyse, maximal 1900 Zeichen):
🏠 **{data['home_team']} (Team 1 – Heim):**
• Kritischer Check zu Form, Heim-Bilanz, Tor-/Gegentorschnitt und Ausfällen (2-3 scharfe Sätze mit echten Zahlen).

✈️ **{data['away_team']} (Team 2 – Auswärts):**
• Kritischer Check zu Form, Auswärts-Bilanz, Tor-/Gegentorschnitt und Ausfällen (2-3 scharfe Sätze mit echten Zahlen).

🔍 **Kritiker-Urteil & Value-Check:**
• Wo liegt die Falle in diesem Spiel? Vergleich der impliziten Quoten-Wahrscheinlichkeit (1 / Quote * 100) mit der Realität auf dem Platz.

===WETTSCHEIN===

Block 2 (Die 3 besten Sporttip-Märkte für dieses Spiel, maximal 950 Zeichen):
Wähle aus ALLEN Sporttip-Kategorien oben die 3 stärksten Picks für genau dieses Spiel aus:
1️⃣ **[Exakter Sporttip-Markt, z. B. 2-Weg (bei Unentschieden Einsatz zurück) / Doppelte Chance / Endergebnis - Vorzeitige Auszahlung (2up)]:** **[Konkreter Tipp mit deutschem Teamnamen]** *(Risiko: Niedrig/Mittel/Hoch)*
• **Erklärung & Wieso:** [Kurze Erklärung der Wettart + Statistik-Begründung]

2️⃣ **[Exakter Sporttip-Markt, z. B. Over/Under Tore / Erzielen beide Teams ein Tor? / Team 1 - Over/Under Tore]:** **[Konkreter Tipp]**
• **Erklärung & Wieso:** [Bedeutung + harte Zahlen zu Toren & Gegentoren]

3️⃣ **[Exakter Sporttip-Spezialmarkt, z. B. Doppelte Chance und Over/Under 1.5 / 1-X-2 und Over/Under 2.5 / Gewinnt Team 1 mindestens eine Halbzeit? / 1. Halbzeit - Over/Under Tore]:** **[Konkreter Tipp mit deutschem Teamnamen]**
• **Erklärung & Wieso:** [Warum dieser Kombi-/Halbzeit-Markt auf Sporttip den besten Value liefert]

===TORE_SPIELER===

Block 3 (Sporttip-Markt «Spieler erzielt ein Tor» – 3 Kandidaten, maximal 900 Zeichen):
Wähle die **3 besten Kandidaten** für **`Spieler erzielt ein Tor`** aus den Daten oben (über beide Teams verteilt):
1. **[Spielername]** (*[Deutscher Teamname]*) – **[🟢 Eher sicher / 🟡 Mittel / 🔴 Eher unsicher]** *(~XX%)*
   • *Wieso:* [Saison-Tore, Startelf-Quote, Torschüsse/Elfmeter & gegnerische Abwehr]
2. **[Spielername 2]** (*[Deutscher Teamname]*) – **[🟢 Eher sicher / 🟡 Mittel / 🔴 Eher unsicher]** *(~XX%)*
   • *Wieso:* [1 kurzer Satz mit Statistik-Begründung]
3. **[Spielername 3]** (*[Deutscher Teamname]*) – **[🟢 Eher sicher / 🟡 Mittel / 🔴 Eher unsicher]** *(~XX%)*
   • *Wieso:* [1 kurzer Satz mit Statistik-Begründung]

===VORLAGEN_SPIELER===

Block 4 (Sporttip-Markt «Spieler Torvorlagen» – 3 Kandidaten, maximal 900 Zeichen):
Wähle die **3 besten Kandidaten** für **`Spieler Torvorlagen`** aus den Daten oben (über beide Teams verteilt):
1. **[Spielername]** (*[Deutscher Teamname]*) – **[🟢 Eher sicher / 🟡 Mittel / 🔴 Eher unsicher]** *(~XX%)*
   • *Wieso:* [Saison-Vorlagen, Schlüsselpässe/Spiel, Startelf-Quote & Risiko-Hinweis]
2. **[Spielername 2]** (*[Deutscher Teamname]*) – **[🟢 Eher sicher / 🟡 Mittel / 🔴 Eher unsicher]** *(~XX%)*
   • *Wieso:* [1 kurzer Satz mit Statistik-Begründung]
3. **[Spielername 3]** (*[Deutscher Teamname]*) – **[🟢 Eher sicher / 🟡 Mittel / 🔴 Eher unsicher]** *(~XX%)*
   • *Wieso:* [1 kurzer Satz mit Statistik-Begründung]

Verzichte auf Floskeln oder Gewinngarantien.
"""
    text = run_gemini(prompt)
    if "===WETTSCHEIN===" in text and "===TORE_SPIELER===" in text and "===VORLAGEN_SPIELER===" in text:
        part1, rest1 = text.split("===WETTSCHEIN===", 1)
        part2, rest2 = rest1.split("===TORE_SPIELER===", 1)
        part3, part4 = rest2.split("===VORLAGEN_SPIELER===", 1)
        return part1.strip(), part2.strip(), part3.strip(), part4.strip()
    elif "===WETTSCHEIN===" in text:
        part1, part2 = text.split("===WETTSCHEIN===", 1)
        fallback_goals = "\n".join(f"• {s}" for s in (data["home_scorers"][:2] + data["away_scorers"][:1]))
        fallback_assists = "\n".join(f"• {a}" for a in (data["home_assisters"][:2] + data["away_assisters"][:1]))
        return part1.strip(), part2.strip(), fallback_goals, fallback_assists

    fallback_goals = "\n".join(f"• {s}" for s in (data["home_scorers"][:2] + data["away_scorers"][:1]))
    fallback_assists = "\n".join(f"• {a}" for a in (data["home_assisters"][:2] + data["away_assisters"][:1]))
    return text.strip(), "Siehe Analyse oben.", fallback_goals, fallback_assists


def _collect_kombi_fixtures(days_to_check: list[int], search_term: str, time_filter: dict) -> tuple[list, set]:
    raw_fixtures = []
    for offset in days_to_check:
        d_str = (datetime.now(SWISS_TZ) + timedelta(days=offset)).strftime("%Y-%m-%d")
        raw_fixtures.extend(get_fixtures_by_date(d_str))

    active_sport_keys = set()
    matching_games = []
    seen_fixture_ids = set()

    for item in raw_fixtures:
        f_id = item["fixture"]["id"]
        if f_id in seen_fixture_ids:
            continue

        if not is_upcoming_match(item):
            continue

        ts = item["fixture"]["timestamp"]
        raw_country = item["league"]["country"]
        league_name = item["league"]["name"]
        raw_home = item["teams"]["home"]["name"]
        raw_away = item["teams"]["away"]["name"]

        if not is_mens_senior_match(f"{raw_country} {league_name}", raw_home, raw_away):
            continue

        if time_filter and not matches_time_filter(ts, time_filter):
            continue

        de_country = to_german_country_name(raw_country)
        de_home = to_german_team_name(raw_home)
        de_away = to_german_team_name(raw_away)
        searchable = f"{raw_country} {de_country} {league_name} {raw_home} {de_home} {raw_away} {de_away}".lower()

        if search_term and search_term not in searchable:
            continue

        seen_fixture_ids.add(f_id)
        matching_games.append(item)

        l_id = item["league"]["id"]
        if l_id in LEAGUE_TO_ODDS_KEY:
            active_sport_keys.add(LEAGUE_TO_ODDS_KEY[l_id])

    return matching_games, active_sport_keys


def build_kombi_ticket(count: int, league_filter: str = None, goals_only: bool = False, time_filter: dict = None) -> tuple[str, int]:
    search_term = normalize_filter_term(league_filter)

    initial_days = [0, 1] if search_term else [0]
    matching_games, active_sport_keys = _collect_kombi_fixtures(initial_days, search_term, time_filter)

    if len(matching_games) < count:
        matching_games, active_sport_keys = _collect_kombi_fixtures([0, 1, 2], search_term, time_filter)

    if not matching_games:
        if LAST_API_ERROR:
            return f"⚠️ **API-Football Meldung:** `{LAST_API_ERROR}`\n*(Nutze `!limit` für deinen aktuellen Verbrauch.)*", 0
        filter_parts = []
        if time_filter:
            filter_parts.append(f"**{time_filter['label']}**")
        if league_filter:
            filter_parts.append(f"**{league_filter}**")
        if filter_parts:
            return f"In den nächsten 3 Tagen wurden keine bevorstehenden Männer-Spiele für {' in '.join(filter_parts)} gefunden.", 0
        return "Aktuell stehen keine bevorstehenden Spiele für eine Kombi an.", 0

    all_odds_games = []
    for s_key in list(active_sport_keys)[:10]:
        all_odds_games.extend(fetch_odds_for_sport(s_key, "h2h,totals"))
    all_odds_games.extend(fetch_odds_for_sport("upcoming", "h2h,totals"))

    candidates_with_odds = []
    candidates_without_odds = []

    for item in matching_games:
        if not is_upcoming_match(item):
            continue

        f_id = item["fixture"]["id"]
        raw_home = item["teams"]["home"]["name"]
        raw_away = item["teams"]["away"]["name"]
        de_home = to_german_team_name(raw_home)
        de_away = to_german_team_name(raw_away)
        de_country = to_german_country_name(item["league"]["country"])
        league = f"{de_country} – {item['league']['name']}"
        kickoff = format_swiss_time(item["fixture"]["timestamp"], include_date=True)
        h_kw = raw_home.split()[0].lower()
        a_kw = raw_away.split()[0].lower()

        matched_odds = None
        for og in all_odds_games:
            if not is_upcoming_odds_game(og):
                continue
            if h_kw in og.get("home_team", "").lower() or a_kw in og.get("away_team", "").lower():
                h2h = {"1": 0.0, "X": 0.0, "2": 0.0}
                totals = {"line": 2.5, "over": 0.0, "under": 0.0}
                for b in og.get("bookmakers", []):
                    for m in b.get("markets", []):
                        if m["key"] == "h2h":
                            for o in m["outcomes"]:
                                n = o["name"].lower()
                                p = float(o["price"])
                                if n == "draw":
                                    h2h["X"] = max(h2h["X"], p)
                                elif h_kw in n:
                                    h2h["1"] = max(h2h["1"], p)
                                elif a_kw in n:
                                    h2h["2"] = max(h2h["2"], p)
                        elif m["key"] == "totals":
                            for o in m["outcomes"]:
                                pt = o.get("point", 2.5)
                                p = float(o["price"])
                                if o["name"].lower() == "over":
                                    totals["line"] = pt
                                    totals["over"] = max(totals["over"], p)
                                elif o["name"].lower() == "under":
                                    totals["under"] = max(totals["under"], p)
                if h2h["1"] > 0:
                    matched_odds = {
                        "1": h2h["1"],
                        "X": h2h["X"],
                        "2": h2h["2"],
                        "line": totals["line"],
                        "over": totals["over"],
                        "under": totals["under"],
                    }
                break

        if matched_odds:
            min_win_odd = min(matched_odds["1"], matched_odds["2"])
            candidates_with_odds.append({
                "fixture_id": f_id,
                "ts": item["fixture"]["timestamp"],
                "match": f"{de_home} vs. {de_away}",
                "league": league,
                "kickoff": kickoff,
                "odds": matched_odds,
                "min_odd": min_win_odd
            })
        elif league_filter or time_filter:
            candidates_without_odds.append({
                "fixture_id": f_id,
                "ts": item["fixture"]["timestamp"],
                "match": f"{de_home} vs. {de_away}",
                "league": league,
                "kickoff": kickoff,
                "odds": None,
                "min_odd": 99.0
            })

    candidates_with_odds.sort(key=lambda x: x["ts"])
    candidates_without_odds.sort(key=lambda x: x["ts"])
    candidates = candidates_with_odds + candidates_without_odds

    if not candidates:
        return "Aktuell wurden für die bevorstehenden Spiele noch keine ausreichenden Daten/Quoten gefunden.", 0

    actual_count = min(count, len(candidates))
    note_prefix = ""
    if count > len(candidates):
        scope_bits = []
        if time_filter:
            scope_bits.append(f"um **{time_filter['label']}**")
        if league_filter:
            scope_bits.append(f"in **{league_filter}**")
        scope_txt = " ".join(scope_bits) if scope_bits else "aktuell"
        note_prefix = f"ℹ️ *Hinweis: Es stehen insgesamt **{len(candidates)}** bevorstehende Spiele {scope_txt} an – ich habe dir daraus die maximale **{actual_count}er-Kombi** gebaut.*\n\n"

    shortlist = candidates[:min(actual_count + 4, 16)]

    enriched_list = []
    for c in shortlist:
        pred_res = cached_get(
            f"{FOOTBALL_BASE}/predictions",
            headers=FOOTBALL_HEADERS,
            params={"fixture": c["fixture_id"]}
        )
        p_list = pred_res.get("response", []) if isinstance(pred_res, dict) else []
        p_obj = p_list[0] if p_list else {}
        advice = p_obj.get("predictions", {}).get("advice", "Keine")
        uo_advice = p_obj.get("predictions", {}).get("under_over", "k.A.")
        teams_node = p_obj.get("teams", {})
        h_goals = teams_node.get("home", {}).get("league", {}).get("goals", {})
        a_goals = teams_node.get("away", {}).get("league", {}).get("goals", {})
        h_gf = h_goals.get("for", {}).get("average", {}).get("home", "?")
        h_ga = h_goals.get("against", {}).get("average", {}).get("home", "?")
        a_gf = a_goals.get("for", {}).get("average", {}).get("away", "?")
        a_ga = a_goals.get("against", {}).get("average", {}).get("away", "?")

        if c["odds"]:
            o = c["odds"]
            odds_info = (
                f"1/X/2: {o['1']} / {o['X']} / {o['2']} | "
                f"Over {o['line']}: {o['over']} / Under {o['line']}: {o['under']}"
            )
        else:
            odds_info = "Quoten: Aus Statistik ableiten"

        enriched_list.append(
            f"- {c['kickoff']} | {c['match']} ({c['league']}) | {odds_info} | "
            f"Tore-Schnitt Heim: {h_gf} erzielt/{h_ga} kassiert, Gast: {a_gf} erzielt/{a_ga} kassiert | "
            f"Modell-Tendenz: {advice} (Tore: {uo_advice})"
        )

    focus_parts = []
    if time_filter:
        focus_parts.append(f"Anstosszeit: **{time_filter['label']}**")
    if league_filter:
        focus_parts.append(f"Wettbewerb: **{league_filter}**")
    league_instruction = " | ".join(focus_parts) if focus_parts else "Wettbewerb-Fokus: Bevorstehende Spiele."

    if goals_only:
        market_mix_rule = (
            "- **NUR SPORTTIP TOR-MÄRKTE NUTZEN:** Wähle für jedes Spiel ausschliesslich einen dieser Sporttip-Märkte:\n"
            "  • `Over/Under Tore` (Over 1.5 / Over 2.5 / Under 2.5 / Under 3.5)\n"
            "  • `Erzielen beide Teams ein Tor?` (Ja / Nein)\n"
            "  • `Beide Teams erzielen ein Tor + Over/Under 2.5`\n"
            "  • `Team 1 - Over/Under Tore` oder `Team 2 - Over/Under Tore` (Over 1.5)\n"
            "  • `1. Halbzeit - Over/Under Tore` (Over 0.5)"
        )
    else:
        market_mix_rule = (
            "- **ALLE DEUTSCHEN SPORTTIP-MÄRKTE AUSNUTZEN & MISCHEN (NICHT NUR ENDERGEBNIS!):** Wähle pro Spiel den besten Markt aus Sporttips echtem Angebot:\n"
            "  • `Endergebnis` (1/2) oder `Endergebnis - Vorzeitige Auszahlung (2up)` (bei 2 Toren Vorsprung sofort gewonnen)\n"
            "  • `Doppelte Chance` (1X/X2) – Gewinn bei Sieg oder Unentschieden\n"
            "  • `2-Weg (bei Unentschieden Einsatz zurück)` – bei Sieg Geld, bei Remis Einsatz zurück\n"
            "  • `Over/Under Tore` (Over 1.5 / Over 2.5 / Under 2.5 / Under 3.5)\n"
            "  • `Erzielen beide Teams ein Tor?` (Ja/Nein)\n"
            "  • `Doppelte Chance und Over/Under 1.5` oder `1-X-2 und Over/Under 2.5`\n"
            "  • `Team 1 - Over/Under Tore` / `Team 2 - Over/Under Tore` (Over 1.5)\n"
            "  • `Gewinnt Team 1 mindestens eine Halbzeit?` (Ja) oder `1. Halbzeit - Over/Under Tore` (Over 0.5)"
        )

    prompt = f"""
Du bist der weltbeste, strengste Sportwetten-Kritiker für **Sporttip (Swisslos, Deutschschweiz)**.
Baue aus den folgenden bevorstehenden Spielen eine gnadenlos durchdachte **{actual_count}er-Kombiwette** mit den stärksten, treffsichersten Picks.
{league_instruction}

Verfügbare Spiele (bereits mit deutschen Sporttip-Teamnamen):
{chr(10).join(enriched_list)}

KRITIKER- & SPORTTIP-REGELN:
- Wähle exakt **{actual_count}** verschiedene Spiele aus der Liste oben.
- Verwende ausschliesslich die **deutschen Teamnamen** aus der Liste oben!
{market_mix_rule}
- Nenne bei JEDEM Spiel den **exakten Sporttip-Marktnamen**, den **konkreten Tipp mit deutschem Teamnamen** UND schreibe kurz dazu, **was die Wette bedeutet**!
- Keine Eckbälle, keine Karten.
- Gib pro Spiel die realistische Einzelquote an und multipliziere am Ende alle {actual_count} Einzelquoten korrekt zur **Gesamtquote**!

Format (halte jeden Eintrag kompakt auf 2 Zeilen, damit alle {actual_count} Spiele sauber Platz haben):
**1. [Heimteam DE] vs. [Auswärtsteam DE]** ([Datum & Uhrzeit]) → **[Sporttip-Markt]: [Konkreter Tipp]** *(Quote: ~X.XX)*
• **Erklärung & Kritiker-Check:** [Kurze Bedeutung der Wette, z. B. "Bei Sieg Geld, bei Remis Einsatz zurück" oder "Mindestens 2 Tore im Spiel"] – [1 knapper Satz Statistik-Begründung]

(Weiter fortlaufend bis **{actual_count}.** ...)

💰 **Geschätzte Gesamtquote:** ~**XX.XX**
🧠 **Kritiker-Fazit:** [Ehrliche Einschätzung zur Trefferwahrscheinlichkeit & Risiko dieser {actual_count}er-Kombi]
"""
    return note_prefix + run_gemini(prompt), actual_count


def scan_sharp_money() -> str:
    today = datetime.now(SWISS_TZ).strftime("%Y-%m-%d")
    fixtures = get_fixtures_by_date(today)

    active_sport_keys = set()
    for item in fixtures:
        if not is_upcoming_match(item):
            continue
        l_id = item["league"]["id"]
        if l_id in LEAGUE_TO_ODDS_KEY:
            active_sport_keys.add(LEAGUE_TO_ODDS_KEY[l_id])

    if not active_sport_keys:
        active_sport_keys = {"upcoming"}

    all_odds_games = []
    for s_key in list(active_sport_keys)[:6]:
        all_odds_games.extend(fetch_odds_for_sport(s_key, "h2h"))

    value_spots = []

    for game in all_odds_games:
        if not is_upcoming_odds_game(game):
            continue

        raw_home = game.get("home_team", "")
        raw_away = game.get("away_team", "")
        if not is_mens_senior_match("", raw_home, raw_away):
            continue

        de_home = to_german_team_name(raw_home)
        de_away = to_german_team_name(raw_away)

        commence = game.get("commence_time", "")
        bookmakers = game.get("bookmakers", [])
        if len(bookmakers) < 3:
            continue

        pinnacle_prices = {}
        soft_best = {}

        for b in bookmakers:
            b_key = b.get("key", "")
            for m in b.get("markets", []):
                if m["key"] == "h2h":
                    for o in m["outcomes"]:
                        name = o["name"]
                        price = float(o["price"])
                        if b_key == "pinnacle":
                            pinnacle_prices[name] = price
                        else:
                            if name not in soft_best or price > soft_best[name][0]:
                                soft_best[name] = (price, b.get("title", b_key))

        if len(pinnacle_prices) >= 2:
            raw_probs = {k: 1.0 / v for k, v in pinnacle_prices.items() if v > 0}
            overround = sum(raw_probs.values())
            if overround > 0:
                true_probs = {k: prob / overround for k, prob in raw_probs.items()}
                for outcome_name, true_prob in true_probs.items():
                    if outcome_name in soft_best:
                        best_price, bookie_name = soft_best[outcome_name]
                        ev_percent = (true_prob * best_price - 1.0) * 100.0
                        if ev_percent >= 1.5:
                            pick_label = "Unentschieden (X)" if outcome_name.lower() == "draw" else f"Sieg {to_german_team_name(outcome_name)}"
                            value_spots.append({
                                "match": f"{de_home} vs. {de_away}",
                                "pick": pick_label,
                                "sharp_odd": pinnacle_prices[outcome_name],
                                "soft_odd": best_price,
                                "bookie": bookie_name,
                                "true_prob": round(true_prob * 100, 1),
                                "ev": round(ev_percent, 2),
                                "time": commence[:16].replace("T", " ")
                            })
        else:
            all_prices_by_outcome = {}
            for b in bookmakers:
                for m in b.get("markets", []):
                    if m["key"] == "h2h":
                        for o in m["outcomes"]:
                            all_prices_by_outcome.setdefault(o["name"], []).append((float(o["price"]), b.get("title", "")))
            for outcome_name, price_list in all_prices_by_outcome.items():
                if len(price_list) >= 3:
                    price_list.sort(key=lambda x: x[0])
                    sharpest_odd = price_list[0][0]
                    highest_odd, high_bookie = price_list[-1]
                    diff_pct = ((highest_odd / sharpest_odd) - 1.0) * 100.0
                    if diff_pct >= 9.0:
                        pick_label = "Unentschieden (X)" if outcome_name.lower() == "draw" else f"Sieg {to_german_team_name(outcome_name)}"
                        value_spots.append({
                            "match": f"{de_home} vs. {de_away}",
                            "pick": pick_label,
                            "sharp_odd": sharpest_odd,
                            "soft_odd": highest_odd,
                            "bookie": high_bookie,
                            "true_prob": round((1.0 / sharpest_odd) * 100, 1),
                            "ev": round(diff_pct / 2, 2),
                            "time": commence[:16].replace("T", " ")
                        })

    if not value_spots:
        return "Aktuell wurden für bevorstehende Spiele keine extremen Sharp-Money-Abweichungen (Pinnacle vs. Soft-Bookies) gefunden. Die Quoten sind gerade sehr effizient eingepreist."

    value_spots.sort(key=lambda x: x["ev"], reverse=True)
    top_spots = value_spots[:5]

    raw_summary = "\n".join(
        f"- {s['match']} | Konkreter Tipp: **{s['pick']}** | Sharp-Quote (Pinnacle/Tief): {s['sharp_odd']} (Wahrsch. ~{s['true_prob']}%) vs. Soft-Quote: {s['soft_odd']} ({s['bookie']}) | Value-Edge: +{s['ev']}%"
        for s in top_spots
    )

    prompt = f"""
Du bist ein strenger Sharp-Money- & Quoten-Kritiker für Sporttip (Deutsch). Erkläre dem Nutzer kompakt auf Deutsch, wo bei bevorstehenden Spielen Profi-Geld (Sharp Money) fliesst, weil scharfe Buchmacher wie Pinnacle ihre Quote bereits stark gesenkt haben, während andere Anbieter noch höhere Quoten anbieten.
Nutze ausschliesslich die deutschen Teamnamen aus der Liste!

Gefundene Value-Spots:
{raw_summary}

Erstelle eine übersichtliche Discord-Auswertung (maximal 2200 Zeichen):
Liste die Top-Spots auf mit:
- **Spiel & auf wen tippen (Sporttip: Endergebnis / 2-Weg):** (z. B. Sieg Team X oder Unentschieden)
- **Quoten-Vergleich:** Sharp-Quote vs. Markt-Quote + **Value-Vorteil (+X%)**
- **Kritiker-Check:** 1 kurzer Satz, warum diese Quotenbewegung echtes Profi-Interesse zeigt.
"""
    return run_gemini(prompt)


@bot.event
async def on_ready():
    print(f"Eingeloggt als {bot.user} – Sporttip-Profi-Kritiker-Bot (Nur bevorstehende Spiele) ist bereit!")


@bot.command(name="hilfe", aliases=["befehle", "commands", "info", "help"])
async def hilfe(ctx):
    embed = discord.Embed(
        title="📋 Alle Befehle – Sporttip Profi-Kritiker-Bot (Deutsch)",
        description="Alle Teamnamen und Wettmärkte sind 1:1 auf **Sporttip (Swisslos) auf Deutsch** abgestimmt – es werden ausschliesslich **noch nicht gestartete Spiele** angezeigt:",
        color=discord.Color.purple()
    )
    embed.add_field(
        name="⚽ 1. Heutige (noch offene) Spiele anzeigen",
        value=(
            "• **`!heute`** → Zeigt alle heute noch bevorstehenden Männer-Profi-Spiele auf Deutsch in Schweizer Zeit.\n"
            "• **`!heute <Land/Liga>`** → Filtert gezielt (z. B. `!heute schweiz`, `!heute champions league`, `!heute bundesliga`)."
        ),
        inline=False
    )
    embed.add_field(
        name="📊 2. Gnadenlose Profi-Kritiker Spiel- & Spieler-Analyse",
        value=(
            "• **`!analyse <Teamname>`** → Analysiert das nächste bevorstehende Spiel und wählt aus allen echten Sporttip-Märkten (*Endergebnis 2up*, *2-Weg*, *Doppelte Chance*, *Over/Under Tore*, *1-X-2 + Over/Under*, *Spieler erzielt ein Tor*, *Spieler Torvorlagen*) die weltbesten Tipps mit deutschen Teamnamen.\n"
            "• *Beispiele:* `!analyse Bayern München`, `!analyse FC Arsenal`, `!analyse Neapel`, `!analyse FC Basel`"
        ),
        inline=False
    )
    embed.add_field(
        name="🎟️ 3. Kombi-Generator (nach Uhrzeit, Liga & Wettart filterbar)",
        value=(
            "• **`!kombi <Anzahl>`** → Baut eine gemischte Kombi aus allen Sporttip-Märkten.\n"
            "• **`!kombi <Anzahl> <Uhrzeit>`** → Nur Spiele zu dieser Anstosszeit (z. B. `!kombi 4 12 uhr`, `!kombi 5 15:30`, `!kombi 6 ab 20 uhr` oder `!kombi von spielen welche um 12 uhr beginnen`).\n"
            "• **`!kombi <Anzahl> <Wettbewerb>`** → Nur für diesen Wettbewerb (z. B. `!kombi 10 champions league`, `!kombi 5 bundesliga`).\n"
            "• **`!kombi <Anzahl> tore`** → Reine Tor-Kombi (z. B. `!kombi 5 tore`)."
        ),
        inline=False
    )
    embed.add_field(
        name="🔥 4. Sharp-Money & Value-Scanner",
        value=(
            "• **`!value`** → Vergleicht Profi-Buchmacher (Pinnacle) mit dem Markt und zeigt dir bevorstehende Spiele, bei denen Profi-Geld die Quoten gedrückt hat."
        ),
        inline=False
    )
    embed.add_field(
        name="📖 5. Sporttip-Wettarten-Lexikon & Status",
        value=(
            "• **`!begriffe`** (oder `!wettarten`) → Erklärt alle deutschen Sporttip-Märkte (2up, 2-Weg, Doppelte Chance, Kombi-Märkte, Handicap usw.).\n"
            "• **`!limit`** → Zeigt dein verbleibendes API-Tageskontingent an.\n"
            "• **`!ping`** → Prüft, ob der Bot online ist.\n"
            "• **`!hilfe`** → Zeigt jederzeit diese Übersicht."
        ),
        inline=False
    )
    embed.set_footer(text="Tipp: Du kannst Uhrzeit und Liga auch kombinieren, z. B. !kombi 5 15:30 bundesliga")
    await ctx.send(embed=embed)


@bot.command(name="begriffe", aliases=["wettarten", "lexikon", "erklaerung"])
async def begriffe(ctx):
    embed = discord.Embed(
        title="📖 Sporttip-Lexikon (Deutsch): Was bedeutet welcher Markt?",
        description="Erklärung der wichtigsten originalen Sporttip-Wettmärkte:",
        color=discord.Color.teal()
    )
    embed.add_field(
        name="1️⃣ Endergebnis & Vorzeitige Auszahlung (2up)",
        value=(
            "• **Endergebnis (1 / X / 2):** 1 = Heimsieg, X = Unentschieden, 2 = Auswärtssieg.\n"
            "• **Endergebnis - Vorzeitige Auszahlung (2up):** Führt dein Team irgendwann mit **2 Toren Vorsprung**, gilt die Wette sofort als gewonnen – auch wenn der Gegner noch ausgleicht."
        ),
        inline=False
    )
    embed.add_field(
        name="🛡️ Doppelte Chance & 2-Weg",
        value=(
            "• **Doppelte Chance (1X / X2 / 12):** 1X = Heimsieg oder Remis | X2 = Remis oder Auswärtssieg | 12 = Heim- oder Auswärtssieg.\n"
            "• **2-Weg (bei Unentschieden Einsatz zurück):** Bei Sieg gibt es Geld, bei Unentschieden bekommst du deinen Einsatz zurück (Quote 1.00)."
        ),
        inline=False
    )
    embed.add_field(
        name="⚽ Over/Under Tore & Erzielen beide Teams ein Tor?",
        value=(
            "• **Over/Under Tore (Over 1.5 / 2.5):** Over 1.5 = mindestens 2 Tore im Spiel | Over 2.5 = mindestens 3 Tore.\n"
            "• **Erzielen beide Teams ein Tor? (Ja / Nein):** Ja = beide Mannschaften treffen mindestens 1x.\n"
            "• **Team 1 / Team 2 - Over/Under Tore:** Wie viele Tore nur diese eine Mannschaft schiesst."
        ),
        inline=False
    )
    embed.add_field(
        name="🔗 Sporttip Kombi-Märkte & Halbzeit-Wetten",
        value=(
            "• **1-X-2 und Over/Under 2.5 / Doppelte Chance und Over/Under 1.5:** Beide Bedingungen müssen im selben Spiel eintreffen.\n"
            "• **Gewinnt Team 1/2 mindestens eine Halbzeit?:** Dein Team muss entweder die 1. oder die 2. Halbzeit gewinnen.\n"
            "• **Handicap / 2-Weg Handicap:** Ein Team startet mit virtuellem Tor-Rückstand oder -Vorsprung."
        ),
        inline=False
    )
    embed.add_field(
        name="👟 Spieler-Märkte",
        value=(
            "• **Spieler erzielt ein Tor:** Der gewählte Spieler muss im Spiel mindestens 1 Tor schiessen.\n"
            "• **Spieler Torvorlagen:** Der gewählte Spieler muss im Spiel mindestens 1 Tor direkt vorlegen (Assist)."
        ),
        inline=False
    )
    await ctx.send(embed=embed)


@bot.command(name="limit", aliases=["status", "quota"])
async def limit(ctx):
    def check_quota():
        try:
            res = requests.get(
                f"{FOOTBALL_BASE}/status",
                headers=FOOTBALL_HEADERS,
                timeout=10
            ).json()
            if res.get("errors"):
                return f"❌ **API-Football Fehler:** `{res['errors']}`"
            resp = res.get("response", {})
            if isinstance(resp, list) and resp:
                resp = resp[0]
            reqs = resp.get("requests", {}) if isinstance(resp, dict) else {}
            sub = resp.get("subscription", {}) if isinstance(resp, dict) else {}
            return (
                f"📊 **API-Football Kontingent ({sub.get('plan', 'Free')} Plan)**\n"
                f"• Verbraucht heute: **{reqs.get('current', '?')} / {reqs.get('limit_day', '?')} Anfragen**\n"
                f"• Account aktiv: **{'Ja' if sub.get('active') else 'Nein'}**"
            )
        except Exception as e:
            return f"⚠️ Status konnte nicht abgerufen werden: `{e}`"

    msg = await asyncio.to_thread(check_quota)
    await ctx.send(msg)


@bot.command()
async def ping(ctx):
    await ctx.send("Pong! Sporttip-Profi-Kritiker-Bot (Deutsch) läuft. Schreib **`!hilfe`** für alle Befehle.")


@bot.command()
async def heute(ctx, *, filter_query: str = None):
    async with ctx.typing():
        chunks = await asyncio.to_thread(fetch_today_matches, filter_query)
        if not chunks:
            if LAST_API_ERROR:
                await ctx.send(f"⚠️ **API-Football Meldung:** `{LAST_API_ERROR}`\n*(Nutze `!limit` für deinen aktuellen Verbrauch.)*")
                return
            msg = (
                f"Heute keine noch bevorstehenden Männer-Sporttip-Spiele gefunden für **{filter_query}**."
                if filter_query else
                "Heute stehen keine noch nicht begonnenen Spiele mehr an."
            )
            await ctx.send(msg)
            return

        total_pages = len(chunks)
        for idx, chunk in enumerate(chunks, start=1):
            title = (
                f"⚽ Bevorstehende Sporttip-Spiele heute ({filter_query})"
                if filter_query else
                "⚽ Bevorstehende Sporttip-Spiele heute (Deutsch – Nur Männer-Ligen)"
            )
            if total_pages > 1:
                title += f" [{idx}/{total_pages}]"

            embed = discord.Embed(
                title=title,
                description=chunk,
                color=discord.Color.blue()
            )
            if idx == total_pages:
                embed.set_footer(text="Befehle: !analyse <Team> | !kombi 4 12 uhr | !limit | !hilfe")
            await ctx.send(embed=embed)


@bot.command()
async def analyse(ctx, *, team: str = None):
    if not team:
        await ctx.send("Bitte gib ein Team an, z. B. `!analyse Bayern München`, `!analyse FC Arsenal` oder `!analyse FC Basel`.")
        return

    async with ctx.typing():
        data, error = await asyncio.to_thread(fetch_match_data, team)
        if error:
            await ctx.send(error)
            return

        analysis_text, bets_text, goal_players_text, assist_players_text = await asyncio.to_thread(generate_ai_analysis, data)

        odds = data["best_odds"]
        odds_str = (
            f"1: **{odds['1']}** | X: **{odds['X']}** | 2: **{odds['2']}**"
            if odds["1"] > 0 else "Noch keine 1X2-Quoten"
        )

        tot = data["totals_odds"]
        totals_str = (
            f"Over {tot['line']}: **{tot['over']}** | Under {tot['line']}: **{tot['under']}**"
            if tot["over"] > 0 else "Noch keine Tore-Quoten"
        )

        embed = discord.Embed(
            title=f"🧠 Profi-Kritik & Analyse: {data['match']}",
            description=analysis_text[:2300],
            color=discord.Color.green()
        )
        embed.add_field(name="🏆 Wettbewerb", value=data["league"], inline=True)
        embed.add_field(name="🕒 Anstoss (CH)", value=data["kickoff"], inline=True)
        embed.add_field(name="💰 Markt-Quoten (Endergebnis 1/X/2)", value=odds_str, inline=False)
        embed.add_field(name="⚽ Over/Under Tore-Quoten", value=totals_str, inline=False)
        embed.add_field(
            name="🎯 Beste Sporttip-Märkte (Was wetten, Erklärung & Wieso?)",
            value=safe_field_text(bets_text, 950),
            inline=False
        )
        embed.add_field(
            name="⚽ Sporttip: Spieler erzielt ein Tor (Top 3 + Sicherheit)",
            value=safe_field_text(goal_players_text, 950),
            inline=False
        )
        embed.add_field(
            name="👟 Sporttip: Spieler Torvorlagen (Top 3 + Sicherheit)",
            value=safe_field_text(assist_players_text, 950),
            inline=False
        )
        embed.set_footer(text="Sporttip (Swisslos) Deutsch • Nur bevorstehende Spiele • !begriffe für Infos")
        await ctx.send(embed=embed)


@bot.command()
async def kombi(ctx, *, query: str = None):
    anzahl, league_filter, goals_only, time_filter = parse_kombi_query(query)

    if anzahl < 2:
        await ctx.send("Eine Kombi braucht mindestens **2** Spiele, z. B. `!kombi 4 12 uhr` oder `!kombi 10 champions league`.")
        return

    async with ctx.typing():
        result, actual_count = await asyncio.to_thread(
            build_kombi_ticket, anzahl, league_filter, goals_only, time_filter
        )
        chunks = split_text_chunks(result, 3800)
        total_pages = len(chunks)

        tags = []
        if time_filter:
            tags.append(time_filter["label"])
        if league_filter:
            tags.append(league_filter.title())
        if goals_only:
            tags.append("Nur Tor-Märkte")
        scope_label = f" ({' | '.join(tags)})" if tags else ""

        for idx, chunk in enumerate(chunks, start=1):
            title = f"🎟️ Sporttip {actual_count if actual_count > 0 else anzahl}er-Kombi{scope_label}"
            if total_pages > 1:
                title += f" [{idx}/{total_pages}]"

            embed = discord.Embed(
                title=title,
                description=chunk,
                color=discord.Color.gold()
            )
            if idx == total_pages:
                embed.set_footer(text="Nur bevorstehende Spiele • Gesamtquote ist ein Richtwert • Schreib !begriffe für Infos")
            await ctx.send(embed=embed)


@bot.command()
async def value(ctx):
    async with ctx.typing():
        result = await asyncio.to_thread(scan_sharp_money)
        embed = discord.Embed(
            title="🔥 Sharp-Money & Value-Scanner (Pinnacle vs. Markt)",
            description=result[:3800],
            color=discord.Color.red()
        )
        embed.set_footer(text="Nur bevorstehende Spiele • Vergleicht Profi-Quoten (Pinnacle) mit dem Gesamtmarkt")
        await ctx.send(embed=embed)


class HealthCheckHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Sporttip-Bot ist 24/7 online!")

    def log_message(self, format, *args):
        pass


def start_keep_alive_server():
    port = int(os.environ.get("PORT", 10000))
    server = HTTPServer(("0.0.0.0", port), HealthCheckHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()


start_keep_alive_server()
bot.run(DISCORD_TOKEN)
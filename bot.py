import sys
import threading
import uvicorn
from web import create_app
from concurrent.futures import ThreadPoolExecutor, as_completed
import os
import re
import time
import asyncio
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import requests
from requests.adapters import HTTPAdapter
import discord
from discord.ext import commands
from dotenv import load_dotenv
from google import genai
from google.genai import types

# Keys aus .env / Render Environment laden
load_dotenv()
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
ODDS_API_KEY = os.getenv("ODDS_API_KEY")

# Schweizer Zeitzone
try:
    SWISS_TZ = ZoneInfo("Europe/Zurich")
except Exception:
    SWISS_TZ = timezone(timedelta(hours=1))

# Gemini Client mit hartem Timeout
ai_client = genai.Client(
    api_key=GEMINI_API_KEY,
    http_options=types.HttpOptions(timeout=35_000),
)

# Discord Bot Setup
intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents, help_command=None)

ESPN_BASE = "https://site.api.espn.com/apis/site/v2/sports/soccer"
ESPN_STANDINGS_BASE = "https://site.api.espn.com/apis/v2/sports/soccer"

# Persistent HTTP Session mit Connection Pooling
HTTP_SESSION = requests.Session()
HTTP_ADAPTER = HTTPAdapter(pool_connections=14, pool_maxsize=14)
HTTP_SESSION.mount("https://", HTTP_ADAPTER)
HTTP_SESSION.mount("http://", HTTP_ADAPTER)

# Speicher-Cache
API_CACHE = {}
TEAM_BRANDING_CACHE = {}
ESPN_ROSTERS_PRELOADED = False
ODDS_API_QUOTA_EXHAUSTED = False
CACHE_TTL_SECONDS = 600

# Verifizierte MÄNNER-Profi-Ligen (ESPN-Slug -> (Deutscher Titel, Odds-API-Key))
ESPN_MENS_LEAGUES = {
    "uefa.champions": ("International – UEFA Champions League", "soccer_uefa_champs_league"),
    "uefa.europa": ("International – UEFA Europa League", "soccer_uefa_europa_league"),
    "uefa.europa.conf": ("International – UEFA Conference League", "soccer_uefa_europa_conference_league"),
    "uefa.nations": ("International – UEFA Nations League", "soccer_uefa_nations_league"),
    "fifa.worldq.uefa": ("International – WM-Qualifikation Europa", "soccer_fifa_world_cup_qualifiers_europe"),
    "fifa.friendly": ("International – Länderspiele", "soccer_fifa_world_cup"),
    "sui.1": ("Schweiz – Super League", "soccer_switzerland_superleague"),
    "ger.1": ("Deutschland – Bundesliga", "soccer_germany_bundesliga"),
    "ger.2": ("Deutschland – 2. Bundesliga", "soccer_germany_bundesliga2"),
    "ger.dfb_pokal": ("Deutschland – DFB-Pokal", "soccer_germany_dfb_pokal"),
    "eng.1": ("England – Premier League", "soccer_epl"),
    "eng.2": ("England – Championship", "soccer_efl_champ"),
    "eng.fa": ("England – FA Cup", "soccer_fa_cup"),
    "eng.league_cup": ("England – EFL Cup", "soccer_england_efl_cup"),
    "esp.1": ("Spanien – La Liga", "soccer_spain_la_liga"),
    "esp.2": ("Spanien – La Liga 2", "soccer_spain_segunda_division"),
    "esp.copa_del_rey": ("Spanien – Copa del Rey", "soccer_spain_copa_del_rey"),
    "ita.1": ("Italien – Serie A", "soccer_italy_serie_a"),
    "ita.2": ("Italien – Serie B", "soccer_italy_serie_b"),
    "ita.coppa_italia": ("Italien – Coppa Italia", "soccer_italy_coppa_italia"),
    "fra.1": ("Frankreich – Ligue 1", "soccer_france_ligue_one"),
    "fra.2": ("Frankreich – Ligue 2", "soccer_france_ligue_two"),
    "fra.coupe_de_france": ("Frankreich – Coupe de France", "soccer_france_coupe_de_france"),
    "ned.1": ("Niederlande – Eredivisie", "soccer_netherlands_eredivisie"),
    "por.1": ("Portugal – Primeira Liga", "soccer_portugal_primeira_liga"),
    "bel.1": ("Belgien – Pro League", "soccer_belgium_first_div"),
    "aut.1": ("Österreich – Bundesliga", "soccer_austria_bundesliga"),
    "tur.1": ("Türkei – Süper Lig", "soccer_turkey_super_league"),
    "sco.1": ("Schottland – Premiership", "soccer_spl"),
    "gre.1": ("Griechenland – Super League", "soccer_greece_super_league"),
    "den.1": ("Dänemark – Superliga", "soccer_denmark_superliga"),
    "swe.1": ("Schweden – Allsvenskan", "soccer_sweden_allsvenskan"),
    "nor.1": ("Norwegen – Eliteserien", "soccer_norway_eliteserien"),
    "sau.1": ("Saudi-Arabien – Saudi Pro League", "soccer_saudi_arabia_pro_league"),
    "usa.1": ("USA – MLS", "soccer_usa_mls"),
    "bra.1": ("Brasilien – Série A", "soccer_brazil_campeonato"),
    "arg.1": ("Argentinien – Liga Profesional", "soccer_argentina_primera_division"),
}

# Ligen für den Team-Logo-Vorabruf
DOMESTIC_LOGO_SLUGS = (
    "sui.1", "ger.1", "ger.2", "eng.1", "eng.2", "esp.1", "ita.1", "fra.1",
    "ned.1", "por.1", "bel.1", "aut.1", "sco.1", "tur.1", "gre.1", "den.1",
    "swe.1", "nor.1", "cze.1", "cro.1", "rou.1", "cyp.1"
)

# Direkte ESPN-Team-IDs & Klubfarben für 0ms-Sofort-Wappen
ESPN_DIRECT_BRANDING = {
    # Schweiz
    "fc basel": (1896, "#E30613"),
    "bsc young boys": (2722, "#FFCC00"),
    "young boys": (2722, "#FFCC00"),
    "fc zurich": (2910, "#005CA9"),
    "fc zürich": (2910, "#005CA9"),
    "servette": (2909, "#800020"),
    "servette fc": (2909, "#800020"),
    "fc lugano": (2908, "#111111"),
    "fc st. gallen": (2911, "#008D36"),
    "fc luzern": (2907, "#005CA9"),
    # Deutschland
    "bayern munich": (132, "#DC052D"),
    "fc bayern münchen": (132, "#DC052D"),
    "borussia dortmund": (124, "#FDE100"),
    "bayer leverkusen": (131, "#E32221"),
    "bayer 04 leverkusen": (131, "#E32221"),
    "rb leipzig": (11420, "#DD0741"),
    "eintracht frankfurt": (125, "#E1000F"),
    "vfb stuttgart": (134, "#E32219"),
    "borussia monchengladbach": (268, "#111111"),
    "vfl wolfsburg": (138, "#65B32E"),
    "sc freiburg": (126, "#111111"),
    "tsg hoffenheim": (7911, "#1961B5"),
    "tsg 1899 hoffenheim": (7911, "#1961B5"),
    "werder bremen": (137, "#1D9053"),
    "fc augsburg": (3841, "#BA3733"),
    "union berlin": (598, "#EB1923"),
    "mainz": (2950, "#C3141E"),
    "vfl bochum": (121, "#005CA9"),
    "fc st. pauli": (270, "#624839"),
    "fc cologne": (122, "#ED1C24"),
    # England
    "arsenal": (359, "#EF0107"),
    "fc arsenal": (359, "#EF0107"),
    "aston villa": (362, "#670E36"),
    "afc bournemouth": (349, "#DA291C"),
    "bournemouth": (349, "#DA291C"),
    "brentford": (337, "#E30613"),
    "brighton & hove albion": (331, "#0057B8"),
    "brighton and hove albion": (331, "#0057B8"),
    "chelsea": (363, "#034694"),
    "fc chelsea": (363, "#034694"),
    "crystal palace": (384, "#1B458F"),
    "everton": (368, "#003399"),
    "fulham": (370, "#111111"),
    "liverpool": (364, "#C8102E"),
    "fc liverpool": (364, "#C8102E"),
    "manchester city": (382, "#6CABDD"),
    "manchester united": (360, "#DA291C"),
    "newcastle united": (361, "#241F20"),
    "nottingham forest": (393, "#DD0000"),
    "southampton": (376, "#D71920"),
    "tottenham hotspur": (367, "#132257"),
    "west ham united": (371, "#7A263A"),
    "wolverhampton wanderers": (380, "#FDB913"),
    "leicester city": (375, "#003090"),
    "sunderland": (366, "#EB172B"),
    "afc sunderland": (366, "#EB172B"),
    # Spanien
    "real madrid": (86, "#FEBE10"),
    "barcelona": (83, "#A50044"),
    "fc barcelona": (83, "#A50044"),
    "atletico madrid": (1068, "#CB3524"),
    "atlético madrid": (1068, "#CB3524"),
    "sevilla": (243, "#D4021D"),
    "real betis": (244, "#0BB363"),
    "real sociedad": (89, "#0067B1"),
    "villarreal": (102, "#FFE667"),
    "athletic club": (93, "#EE2523"),
    "valencia": (94, "#EE3524"),
    "celta vigo": (85, "#8AC3EE"),
    "celta de vigo": (85, "#8AC3EE"),
    "girona": (9812, "#CD2534"),
    "getafe": (2922, "#005999"),
    "mallorca": (84, "#E20613"),
    "osasuna": (97, "#D91A21"),
    # Italien
    "internazionale": (110, "#010E80"),
    "inter mailand": (110, "#010E80"),
    "ac milan": (103, "#FB090B"),
    "ac mailand": (103, "#FB090B"),
    "juventus": (111, "#111111"),
    "juventus turin": (111, "#111111"),
    "napoli": (114, "#12A0D7"),
    "as roma": (104, "#8E1F2F"),
    "lazio": (112, "#87D8F7"),
    "atalanta": (105, "#1E71B8"),
    "atalanta bc": (105, "#1E71B8"),
    "fiorentina": (109, "#482E92"),
    "bologna": (107, "#1A2F48"),
    "torino": (239, "#8A1E03"),
    # Frankreich
    "paris saint-germain": (160, "#004170"),
    "marseille": (176, "#2FAEE0"),
    "olympique marseille": (176, "#2FAEE0"),
    "lyon": (167, "#004494"),
    "as monaco": (174, "#E51B22"),
    "monaco": (174, "#E51B22"),
    "lille": (166, "#E01E13"),
    "nice": (2502, "#111111"),
    "lens": (175, "#EC1C24"),
    "rennes": (169, "#E4002B"),
    "stade rennes": (169, "#E4002B"),
    "strasbourg": (180, "#009FE3"),
    # Weitere Top-Klubs Europa
    "ajax": (139, "#D2122E"),
    "ajax amsterdam": (139, "#D2122E"),
    "psv eindhoven": (148, "#ED1C24"),
    "feyenoord": (142, "#EE1C25"),
    "az alkmaar": (140, "#DB0029"),
    "fc twente": (152, "#E30613"),
    "fc twente enschede": (152, "#E30613"),
    "benfica": (1929, "#E83030"),
    "benfica lissabon": (1929, "#E83030"),
    "fc porto": (437, "#00428C"),
    "sporting cp": (2250, "#008057"),
    "club brugge": (570, "#005CA9"),
    "anderlecht": (554, "#502E91"),
    "rsc anderlecht": (554, "#502E91"),
    "fc salzburg": (2790, "#DD0741"),
    "sturm graz": (2791, "#111111"),
    "sk sturm graz": (2791, "#111111"),
    "celtic": (256, "#018749"),
    "celtic glasgow": (256, "#018749"),
    "rangers": (257, "#1B458F"),
    "galatasaray": (432, "#A90432"),
    "fenerbahce": (436, "#FFED00"),
    "besiktas": (1895, "#111111"),
    "besiktas jk": (1895, "#111111"),
    "olympiacos": (435, "#D4001A"),
    "olympiakos piraeus": (435, "#D4001A"),
    "olympiakos piräus": (435, "#D4001A"),
    "paok salonika": (438, "#111111"),
    "fc copenhagen": (909, "#005CA9"),
    "fc kopenhagen": (909, "#005CA9"),
    "dinamo zagreb": (597, "#004B93"),
    "red star belgrade": (2554, "#E30613"),
    "roter stern belgrad": (2554, "#E30613"),
}

ODDS_SPORT_TITLE_DE = {
    "soccer_uefa_champs_league": "International – UEFA Champions League",
    "soccer_uefa_europa_league": "International – UEFA Europa League",
    "soccer_uefa_europa_conference_league": "International – UEFA Conference League",
    "soccer_switzerland_superleague": "Schweiz – Super League",
    "soccer_germany_bundesliga": "Deutschland – Bundesliga",
    "soccer_germany_bundesliga2": "Deutschland – 2. Bundesliga",
    "soccer_germany_dfb_pokal": "Deutschland – DFB-Pokal",
    "soccer_epl": "England – Premier League",
    "soccer_efl_champ": "England – Championship",
    "soccer_fa_cup": "England – FA Cup",
    "soccer_england_efl_cup": "England – EFL Cup",
    "soccer_spain_la_liga": "Spanien – La Liga",
    "soccer_spain_segunda_division": "Spanien – La Liga 2",
    "soccer_italy_serie_a": "Italien – Serie A",
    "soccer_italy_serie_b": "Italien – Serie B",
    "soccer_france_ligue_one": "Frankreich – Ligue 1",
    "soccer_france_ligue_two": "Frankreich – Ligue 2",
    "soccer_netherlands_eredivisie": "Niederlande – Eredivisie",
    "soccer_portugal_primeira_liga": "Portugal – Primeira Liga",
    "soccer_belgium_first_div": "Belgien – Pro League",
    "soccer_austria_bundesliga": "Österreich – Bundesliga",
    "soccer_turkey_super_league": "Türkei – Süper Lig",
    "soccer_spl": "Schottland – Premiership",
    "soccer_greece_super_league": "Griechenland – Super League",
    "soccer_denmark_superliga": "Dänemark – Superliga",
    "soccer_sweden_allsvenskan": "Schweden – Allsvenskan",
    "soccer_norway_eliteserien": "Norwegen – Eliteserien",
    "soccer_saudi_arabia_pro_league": "Saudi-Arabien – Saudi Pro League",
    "soccer_usa_mls": "USA – MLS",
    "soccer_brazil_campeonato": "Brasilien – Série A",
    "soccer_argentina_primera_division": "Argentinien – Liga Profesional",
}

PRIORITY_ODDS_LEAGUES = (
    "upcoming",
    "soccer_uefa_champs_league",
    "soccer_uefa_europa_league",
    "soccer_uefa_europa_conference_league",
    "soccer_switzerland_superleague",
    "soccer_germany_bundesliga",
    "soccer_epl",
    "soccer_spain_la_liga",
    "soccer_italy_serie_a",
    "soccer_france_ligue_one",
)

SPORTSDB_LEAGUE_DE = {
    "UEFA Champions League": ("International – UEFA Champions League", "soccer_uefa_champs_league"),
    "UEFA Europa League": ("International – UEFA Europa League", "soccer_uefa_europa_league"),
    "UEFA Conference League": ("International – UEFA Conference League", "soccer_uefa_europa_conference_league"),
    "UEFA Europa Conference League": ("International – UEFA Conference League", "soccer_uefa_europa_conference_league"),
    "Swiss Super League": ("Schweiz – Super League", "soccer_switzerland_superleague"),
    "German Bundesliga": ("Deutschland – Bundesliga", "soccer_germany_bundesliga"),
    "German 2. Bundesliga": ("Deutschland – 2. Bundesliga", "soccer_germany_bundesliga2"),
    "English Premier League": ("England – Premier League", "soccer_epl"),
    "English League Championship": ("England – Championship", "soccer_efl_champ"),
    "Spanish La Liga": ("Spanien – La Liga", "soccer_spain_la_liga"),
    "Italian Serie A": ("Italien – Serie A", "soccer_italy_serie_a"),
    "French Ligue 1": ("Frankreich – Ligue 1", "soccer_france_ligue_one"),
    "Dutch Eredivisie": ("Niederlande – Eredivisie", "soccer_netherlands_eredivisie"),
    "Portuguese Primeira Liga": ("Portugal – Primeira Liga", "soccer_portugal_primeira_liga"),
    "Belgian Pro League": ("Belgien – Pro League", "soccer_belgium_first_div"),
    "Austrian Football Bundesliga": ("Österreich – Bundesliga", "soccer_austria_bundesliga"),
    "Turkish Super Lig": ("Türkei – Süper Lig", "soccer_turkey_super_league"),
    "Scottish Premiership": ("Schottland – Premiership", "soccer_spl"),
    "Greek Super League": ("Griechenland – Super League", "soccer_greece_super_league"),
    "Danish Superliga": ("Dänemark – Superliga", "soccer_denmark_superliga"),
    "Saudi Pro League": ("Saudi-Arabien – Saudi Pro League", "soccer_saudi_arabia_pro_league"),
}

# Deutsche Teamnamen (wie auf Sporttip Schweiz angezeigt)
TEAM_NAME_DE = {
    # Schweiz
    "FC Basel": "FC Basel",
    "FC Basel 1893": "FC Basel",
    "FC Zurich": "FC Zürich",
    "Young Boys": "BSC Young Boys",
    "BSC Young Boys": "BSC Young Boys",
    "Grasshoppers": "Grasshopper Club Zürich",
    "Grasshopper Club Zurich": "Grasshopper Club Zürich",
    "Lausanne": "FC Lausanne-Sport",
    "Lausanne-Sport": "FC Lausanne-Sport",
    "Servette": "Servette FC",
    "Lugano": "FC Lugano",
    "St. Gallen": "FC St. Gallen",
    "Luzern": "FC Luzern",
    "Sion": "FC Sion",
    "Winterthur": "FC Winterthur",
    "Yverdon": "Yverdon-Sport FC",
    "FC Thun": "FC Thun",
    # Deutschland
    "Bayern Munich": "FC Bayern München",
    "Bayer Leverkusen": "Bayer 04 Leverkusen",
    "Borussia Monchengladbach": "Borussia Mönchengladbach",
    "FC Cologne": "1. FC Köln",
    "1. FC Koln": "1. FC Köln",
    "TSG Hoffenheim": "TSG 1899 Hoffenheim",
    "1. FC Union Berlin": "1. FC Union Berlin",
    "Union Berlin": "1. FC Union Berlin",
    "Werder Bremen": "SV Werder Bremen",
    "1. FC Heidenheim 1846": "1. FC Heidenheim",
    "FC Augsburg": "FC Augsburg",
    "VfL Wolfsburg": "VfL Wolfsburg",
    "VfL Bochum": "VfL Bochum",
    "Mainz": "1. FSV Mainz 05",
    "SC Freiburg": "SC Freiburg",
    "Eintracht Frankfurt": "Eintracht Frankfurt",
    "VfB Stuttgart": "VfB Stuttgart",
    "Borussia Dortmund": "Borussia Dortmund",
    "RB Leipzig": "RB Leipzig",
    "FC St. Pauli": "FC St. Pauli",
    "Holstein Kiel": "Holstein Kiel",
    "Hertha Berlin": "Hertha BSC",
    "1. FC Nurnberg": "1. FC Nürnberg",
    "Fortuna Dusseldorf": "Fortuna Düsseldorf",
    # England
    "Arsenal": "FC Arsenal",
    "Liverpool": "FC Liverpool",
    "Chelsea": "FC Chelsea",
    "Tottenham Hotspur": "Tottenham Hotspur",
    "Tottenham": "Tottenham Hotspur",
    "Newcastle United": "Newcastle United",
    "West Ham United": "West Ham United",
    "Brighton & Hove Albion": "Brighton & Hove Albion",
    "Brighton and Hove Albion": "Brighton & Hove Albion",
    "Wolverhampton Wanderers": "Wolverhampton Wanderers",
    "Leicester City": "Leicester City",
    "Ipswich Town": "Ipswich Town",
    "Southampton": "FC Southampton",
    "Everton": "FC Everton",
    "Fulham": "FC Fulham",
    "Brentford": "FC Brentford",
    "AFC Bournemouth": "AFC Bournemouth",
    "Nottingham Forest": "Nottingham Forest",
    "Manchester City": "Manchester City",
    "Manchester United": "Manchester United",
    "Aston Villa": "Aston Villa",
    "Crystal Palace": "Crystal Palace",
    "Sunderland": "AFC Sunderland",
    # Italien
    "Internazionale": "Inter Mailand",
    "Inter": "Inter Mailand",
    "AC Milan": "AC Mailand",
    "Juventus": "Juventus Turin",
    "AS Roma": "AS Rom",
    "Napoli": "SSC Neapel",
    "Lazio": "Lazio Rom",
    "Fiorentina": "AC Florenz",
    "Atalanta": "Atalanta Bergamo",
    "Atalanta BC": "Atalanta Bergamo",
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
    "Hellas Verona": "Hellas Verona",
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
    "Celta de Vigo": "Celta de Vigo",
    "Getafe": "FC Getafe",
    "Girona": "FC Girona",
    "Mallorca": "RCD Mallorca",
    "Espanyol": "Espanyol Barcelona",
    "Osasuna": "CA Osasuna",
    "Alaves": "Deportivo Alavés",
    "Leganes": "CD Leganés",
    "Real Valladolid": "Real Valladolid",
    "Real Madrid": "Real Madrid",
    # Frankreich
    "Paris Saint-Germain": "Paris Saint-Germain",
    "Paris Saint Germain": "Paris Saint-Germain",
    "Marseille": "Olympique Marseille",
    "Lyon": "Olympique Lyon",
    "AS Monaco": "AS Monaco",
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
    "Brest": "Stade Brest",
    # Weitere Top-Klubs Europa
    "Sporting CP": "Sporting Lissabon",
    "Benfica": "Benfica Lissabon",
    "FC Porto": "FC Porto",
    "PSV Eindhoven": "PSV Eindhoven",
    "Feyenoord": "Feyenoord Rotterdam",
    "Ajax": "Ajax Amsterdam",
    "AZ Alkmaar": "AZ Alkmaar",
    "FC Twente": "FC Twente Enschede",
    "Club Brugge": "FC Brügge",
    "Club Brugge KV": "FC Brügge",
    "Union St.-Gilloise": "Royale Union Saint-Gilloise",
    "Anderlecht": "RSC Anderlecht",
    "Galatasaray": "Galatasaray Istanbul",
    "Fenerbahce": "Fenerbahçe Istanbul",
    "Besiktas": "Beşiktaş Istanbul",
    "FC Copenhagen": "FC Kopenhagen",
    "F.C. København": "FC Kopenhagen",
    "FC Midtjylland": "FC Midtjylland",
    "Malmo FF": "Malmö FF",
    "Bodo/Glimt": "FK Bodø/Glimt",
    "Red Star Belgrade": "Roter Stern Belgrad",
    "Dinamo Zagreb": "Dinamo Zagreb",
    "Sparta Prague": "Sparta Prag",
    "Slavia Prague": "Slavia Prag",
    "Slavia Praha": "Slavia Prag",
    "Shakhtar Donetsk": "Schachtar Donezk",
    "Dynamo Kiev": "Dynamo Kiew",
    "Olympiacos": "Olympiakos Piräus",
    "Olympiakos Piraeus": "Olympiakos Piräus",
    "AEK Athens": "AEK Athen",
    "PAOK Salonika": "PAOK Saloniki",
    "Panathinaikos": "Panathinaikos Athen",
    "FC Salzburg": "FC Red Bull Salzburg",
    "Red Bull Salzburg": "FC Red Bull Salzburg",
    "Sturm Graz": "SK Sturm Graz",
    "Rapid Vienna": "SK Rapid Wien",
    "Celtic": "Celtic Glasgow",
    "Rangers": "Glasgow Rangers",
    "Viking": "Viking Stavanger",
    "Viking FK": "Viking Stavanger",
    "Kairat Almaty": "FK Qairat Almaty",
    "FC Kairat": "FK Qairat Almaty",
}

# Bekannte Heimstadien & Kapazitäten
TEAM_STADIUMS = {
    "FC Basel": ("St. Jakob-Park", "Basel", "38512"),
    "FC Zürich": ("Stadion Letzigrund", "Zürich", "26104"),
    "BSC Young Boys": ("Stadion Wankdorf", "Bern", "31500"),
    "Grasshopper Club Zürich": ("Stadion Letzigrund", "Zürich", "26104"),
    "FC St. Gallen": ("kybunpark", "St. Gallen", "19694"),
    "FC Luzern": ("swissporarena", "Luzern", "16490"),
    "Servette FC": ("Stade de Genève", "Genf", "30084"),
    "FC Lugano": ("Stadio di Cornaredo", "Lugano", "6390"),
    "FC Sion": ("Stade de Tourbillon", "Sitten", "14283"),
    "FC Winterthur": ("Stadion Schützenwiese", "Winterthur", "8700"),
    "FC Lausanne-Sport": ("Stade de la Tuilière", "Lausanne", "12544"),
    "FC Thun": ("Stockhorn Arena", "Thun", "10014"),
    "FC Bayern München": ("Allianz Arena", "München", "75024"),
    "Borussia Dortmund": ("Signal Iduna Park", "Dortmund", "81365"),
    "Bayer 04 Leverkusen": ("BayArena", "Leverkusen", "30210"),
    "RB Leipzig": ("Red Bull Arena Leipzig", "Leipzig", "47069"),
    "VfB Stuttgart": ("MHPArena", "Stuttgart", "60058"),
    "Eintracht Frankfurt": ("Deutsche Bank Park", "Frankfurt", "58000"),
    "TSG 1899 Hoffenheim": ("PreZero Arena", "Sinsheim", "30150"),
    "SC Freiburg": ("Europa-Park Stadion", "Freiburg", "34700"),
    "FC Arsenal": ("Emirates Stadium", "London", "60704"),
    "FC Liverpool": ("Anfield", "Liverpool", "61276"),
    "Manchester City": ("Etihad Stadium", "Manchester", "53400"),
    "Manchester United": ("Old Trafford", "Manchester", "74310"),
    "FC Chelsea": ("Stamford Bridge", "London", "40341"),
    "Tottenham Hotspur": ("Tottenham Hotspur Stadium", "London", "62850"),
    "Newcastle United": ("St James' Park", "Newcastle", "52305"),
    "Aston Villa": ("Villa Park", "Birmingham", "42657"),
    "Brighton & Hove Albion": ("American Express Stadium", "Brighton", "31876"),
    "AFC Bournemouth": ("Vitality Stadium", "Bournemouth", "11307"),
    "Real Madrid": ("Santiago Bernabéu", "Madrid", "81044"),
    "FC Barcelona": ("Camp Nou", "Barcelona", "99354"),
    "Atlético Madrid": ("Metropolitano Stadium", "Madrid", "70460"),
    "Real Sociedad San Sebastián": ("Reale Arena", "San Sebastián", "39313"),
    "FC Getafe": ("Coliseum Alfonso Pérez", "Getafe", "16500"),
    "Inter Mailand": ("San Siro", "Mailand", "75817"),
    "AC Mailand": ("San Siro", "Mailand", "75817"),
    "Juventus Turin": ("Allianz Stadium", "Turin", "41507"),
    "SSC Neapel": ("Stadio Diego Armando Maradona", "Neapel", "54726"),
    "AS Rom": ("Stadio Olimpico", "Rom", "70634"),
    "Atalanta Bergamo": ("Gewiss Stadium", "Bergamo", "24950"),
    "Paris Saint-Germain": ("Parc des Princes", "Paris", "47929"),
    "Olympique Marseille": ("Stade Vélodrome", "Marseille", "67394"),
    "Olympique Lyon": ("Groupama Stadium", "Lyon", "59186"),
    "Stade Rennes": ("Roazhon Park", "Rennes", "29778"),
    "Ajax Amsterdam": ("Johan Cruyff Arena", "Amsterdam", "55865"),
    "PSV Eindhoven": ("Philips Stadion", "Eindhoven", "35000"),
    "Feyenoord Rotterdam": ("De Kuip", "Rotterdam", "47500"),
    "AZ Alkmaar": ("AFAS Stadion", "Alkmaar", "19478"),
    "Benfica Lissabon": ("Estádio da Luz", "Lissabon", "64642"),
    "FC Porto": ("Estádio do Dragão", "Porto", "50033"),
    "Sporting Lissabon": ("Estádio José Alvalade", "Lissabon", "50095"),
    "FC Brügge": ("Jan Breydel Stadium", "Brügge", "29042"),
    "RSC Anderlecht": ("Lotto Park", "Brüssel", "21500"),
    "Celtic Glasgow": ("Celtic Park", "Glasgow", "60411"),
    "Glasgow Rangers": ("Ibrox Stadium", "Glasgow", "50817"),
    "FC Red Bull Salzburg": ("Red Bull Arena Salzburg", "Salzburg", "30188"),
    "SK Sturm Graz": ("Merkur Arena", "Graz", "16364"),
    "FC Kopenhagen": ("Parken Stadium", "Kopenhagen", "38065"),
    "Galatasaray Istanbul": ("RAMS Park", "Istanbul", "52280"),
    "Fenerbahçe Istanbul": ("Şükrü Saracoğlu Stadium", "Istanbul", "47834"),
    "Al-Faisaly KSA FC": ("Al Majma'ah Sports City", "Al Majma'ah", "7000"),
}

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
    "schweiz": "schweiz",
    "switzerland": "schweiz",
    "deutschland": "deutschland",
    "germany": "deutschland",
    "italien": "italien",
    "italy": "italien",
    "spanien": "spanien",
    "spain": "spanien",
    "frankreich": "frankreich",
    "france": "frankreich",
    "england": "england",
    "österreich": "österreich",
    "austria": "österreich",
    "türkei": "türkei",
    "turkey": "türkei",
    "belgien": "belgien",
    "belgium": "belgien",
    "niederlande": "niederlande",
    "holland": "niederlande",
    "portugal": "portugal",
    "schottland": "schottland",
    "griechenland": "griechenland",
    "dänemark": "dänemark",
    "schweden": "schweden",
    "norwegen": "norwegen",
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

EXCLUDED_KEYWORDS = (
    "youth", "junior", "junioren", "primavera", "espoirs", "academy",
    "reserve", "oberliga", "regionalliga", "amateur", "non league",
    "eccellenza", "tercera", "nacional b", "state", "regional",
    "women", "womens", "woman", "frauen", "femenina", "femminile", "féminine", "feminino",
    "vrouwen", "ladies", "damallsvenskan", "kvindeliga", "nadeshiko",
    "we league", "nwsl", "wsl", "shebelieves", "arnold clark", "pinatar", "liga f"
)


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


def normalize_filter_term(raw_filter: str) -> str:
    if not raw_filter:
        return ""
    q = raw_filter.lower().strip()
    return FILTER_ALIASES.get(q, q)


def is_mens_senior_match(extra_info: str, home_team: str = "", away_team: str = "") -> bool:
    """Blockiert konsequent alle Frauen-, Jugend-, U- und Reserveteams."""
    home_l = home_team.lower().strip()
    away_l = away_team.lower().strip()
    combined = f"{extra_info.lower()} {home_l} {away_l}"

    if any(kw in combined for kw in EXCLUDED_KEYWORDS):
        return False
    if re.search(r"\b(u-?\d{2}|under\s?\d{2}|sub-?\d{2})\b", combined):
        return False
    if re.search(r"(\(w\)|\bw|\.w\.|_w_)$", home_l) or re.search(r"(\(w\)|\bw|\.w\.|_w_)$", away_l):
        return False
    if ".w." in combined or "_w_" in combined:
        return False
    if re.search(r"\b(ii|b|reserves|next gen)$", home_l) or re.search(r"\b(ii|b|reserves|next gen)$", away_l):
        return False
    if home_l.startswith("jong ") or away_l.startswith("jong "):
        return False
    return True


def cached_get(url: str, headers: dict = None, params: dict = None, ttl: int = CACHE_TTL_SECONDS):
    param_key = tuple(sorted((params or {}).items()))
    cache_key = (url, param_key)
    now = time.time()

    if cache_key in API_CACHE:
        ts, data = API_CACHE[cache_key]
        if now - ts < ttl:
            return data

    req_headers = {
        "User-Agent": "Mozilla/5.0 (compatible; SporttipMatchCenter/3.6; +https://bet-analyst-bot-84mc.onrender.com)",
        "Accept": "application/json",
    }
    if headers:
        req_headers.update(headers)

    for attempt in range(2):
        try:
            response = HTTP_SESSION.get(url, headers=req_headers, params=params, timeout=10)
            if response.status_code == 429:
                time.sleep(0.5)
                continue
            if response.status_code != 200:
                return {}
            data = response.json()
            if data:
                API_CACHE[cache_key] = (now, data)
            return data
        except Exception:
            if attempt == 0:
                time.sleep(0.35)
                continue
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


def parse_iso_timestamp(iso_str: str) -> int:
    if not iso_str:
        return 0
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        return int(dt.timestamp())
    except Exception:
        return 0


def parse_kombi_query(query: str) -> tuple[int, str | None, bool, dict | None]:
    if not query:
        return 3, None, False, None

    text = query.strip()
    time_filter = None

    m_from = re.search(r"\bab\s+(\d{1,2})(?::(\d{2}))?(?:\s*uhr)?\b", text, flags=re.IGNORECASE)
    if m_from:
        h = int(m_from.group(1))
        mins = int(m_from.group(2)) if m_from.group(2) else 0
        if 0 <= h <= 23 and 0 <= mins <= 59:
            time_filter = {"mode": "from", "hour": h, "minute": mins, "label": f"ab {h:02d}:{mins:02d} Uhr"}
            text = (text[:m_from.start()] + " " + text[m_from.end():]).strip()

    if not time_filter:
        m_exact = re.search(r"(?:\bum\s+)?\b(\d{1,2}):(\d{2})(?:\s*uhr)?\b", text, flags=re.IGNORECASE)
        if m_exact:
            h = int(m_exact.group(1))
            mins = int(m_exact.group(2))
            if 0 <= h <= 23 and 0 <= mins <= 59:
                mode = "hour" if mins == 0 else "exact"
                time_filter = {"mode": mode, "hour": h, "minute": mins, "label": f"{h:02d}:{mins:02d} Uhr"}
                text = (text[:m_exact.start()] + " " + text[m_exact.end():]).strip()

    if not time_filter:
        m_hour = re.search(r"(?:\bum\s+)?\b(\d{1,2})\s*uhr\b", text, flags=re.IGNORECASE)
        if m_hour:
            h = int(m_hour.group(1))
            if 0 <= h <= 23:
                time_filter = {"mode": "hour", "hour": h, "minute": None, "label": f"{h:02d}:00 Uhr"}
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


def _extract_team_logo(team_obj: dict) -> str:
    if not isinstance(team_obj, dict):
        return ""
    logo = team_obj.get("logo", "")
    if logo:
        return logo
    logos = team_obj.get("logos", [])
    if isinstance(logos, list) and logos:
        return logos[0].get("href", "")
    return ""


def _clean_hex_color(raw_color: str, fallback: str = "#e11d48") -> str:
    c = (raw_color or "").strip().lstrip("#")
    if re.fullmatch(r"[0-9a-fA-F]{6}", c):
        return f"#{c}"
    return fallback


def _team_dedup_token(name: str) -> str:
    """Normalisiert Teamnamen für saubere Deduplizierung zwischen den Quellen."""
    low = (name or "").lower()
    low = low.replace("ø", "o").replace("ö", "o").replace("ü", "u").replace("ä", "a").replace("ß", "ss")
    low = re.sub(r"[^a-z0-9\s]", " ", low)
    stop = {"fc", "cf", "sc", "ac", "as", "bsc", "fk", "sk", "ksa", "kv", "vv", "nk", "rsc", "osc", "ogc", "rc", "cd", "rcd", "ca", "us", "ss", "ssc", "1", "1893", "1899", "1907", "1846", "04", "05"}
    parts = [p for p in low.split() if p not in stop and len(p) >= 3]
    return parts[0] if parts else low.strip()


# ==============================================================================
# LOGO & STADION-MEDIA ENGINE (3-STUFIGE WAPPEN-ERKENNUNG)
# ==============================================================================

def _register_team_branding(raw_name: str, de_name: str, logo: str, color: str):
    if not logo:
        return
    for n in (raw_name, de_name):
        if n:
            TEAM_BRANDING_CACHE[n.lower().strip()] = (logo, color)
            tok = _team_dedup_token(n)
            if tok and len(tok) >= 4 and tok not in TEAM_BRANDING_CACHE:
                TEAM_BRANDING_CACHE[tok] = (logo, color)


for _t_key, (_espn_id, _t_col) in ESPN_DIRECT_BRANDING.items():
    _cdn_url = f"https://a.espncdn.com/i/teamlogos/soccer/500/{_espn_id}.png"
    _register_team_branding(_t_key, to_german_team_name(_t_key), _cdn_url, _t_col)


def _preload_espn_team_rosters():
    """Lädt einmalig alle offiziellen Vereinswappen & Farben aus 22 ESPN-Ligen."""
    global ESPN_ROSTERS_PRELOADED
    if ESPN_ROSTERS_PRELOADED:
        return

    def fetch_league_teams(slug):
        data = cached_get(f"{ESPN_BASE}/{slug}/teams", ttl=86400)
        sports = data.get("sports", []) if isinstance(data, dict) else []
        count = 0
        for sp in sports:
            for lg in sp.get("leagues", []):
                for tw in lg.get("teams", []):
                    t = tw.get("team", {})
                    logo = _extract_team_logo(t)
                    col = _clean_hex_color(t.get("color"), "#e11d48")
                    if not logo:
                        continue
                    count += 1
                    for field in (t.get("displayName"), t.get("name"), t.get("shortDisplayName")):
                        if field:
                            _register_team_branding(field, to_german_team_name(field), logo, col)
        return count

    with ThreadPoolExecutor(max_workers=6) as ex:
        results = list(ex.map(fetch_league_teams, DOMESTIC_LOGO_SLUGS))
        if sum(1 for r in results if r > 0) >= 5:
            ESPN_ROSTERS_PRELOADED = True


def _fetch_commons_club_logo(raw_name: str, fallback_color: str) -> tuple[str, str]:
    """Durchsucht gezielt den Datei-Namensraum (File:) von Wikimedia Commons nach Vereinswappen."""
    if not raw_name:
        return "", fallback_color

    clean_q = re.sub(r"\b(KSA|1999|1893|1899)\b", "", raw_name, flags=re.IGNORECASE).strip()
    data = cached_get(
        "https://commons.wikimedia.org/w/api.php",
        params={
            "action": "query",
            "generator": "search",
            "gsrnamespace": "6",
            "gsrsearch": f'"{clean_q}" (logo OR crest OR badge OR escudo OR wappen)',
            "gsrlimit": "3",
            "prop": "imageinfo",
            "iiprop": "url|size",
            "iiurlwidth": "240",
            "format": "json",
        },
        ttl=86400,
    )
    pages = data.get("query", {}).get("pages", {}) if isinstance(data, dict) else {}
    bad_words = ("stadium", "arena", "map", "kit", "jersey", "flag", "photo", "match")

    for page in sorted(pages.values(), key=lambda x: x.get("index", 99)):
        title_l = page.get("title", "").lower()
        if any(bw in title_l for bw in bad_words):
            continue
        ii = page.get("imageinfo", [{}])[0] if page.get("imageinfo") else {}
        thumb = ii.get("thumburl") or ii.get("url") or ""
        w = ii.get("thumbwidth") or ii.get("width") or 0
        h = ii.get("thumbheight") or ii.get("height") or 0
        if not thumb:
            continue
        if w and h and (w / max(h, 1)) > 1.55:
            continue
        return thumb, fallback_color

    return "", fallback_color


def _resolve_team_logo_and_color(raw_name: str, de_name: str, existing_logo: str = "", existing_color: str = "#e11d48", allow_remote: bool = True) -> tuple[str, str]:
    """Findet Vereinswappen (1. ESPN-CDN-Katalog -> 2. 22 ESPN-Ligen -> 3. Wikimedia Commons File-Suche)."""
    if existing_logo:
        _register_team_branding(raw_name, de_name, existing_logo, existing_color)
        return existing_logo, existing_color

    for candidate in (raw_name, de_name):
        if not candidate:
            continue
        c_low = candidate.lower().strip()
        if c_low in TEAM_BRANDING_CACHE:
            return TEAM_BRANDING_CACHE[c_low]
        tok = _team_dedup_token(candidate)
        if tok in TEAM_BRANDING_CACHE:
            return TEAM_BRANDING_CACHE[tok]

    if not allow_remote:
        return "", existing_color

    logo, col = _fetch_commons_club_logo(raw_name, existing_color)
    if logo:
        _register_team_branding(raw_name, de_name, logo, col)
        return logo, col

    return "", existing_color


def fetch_stadium_media(venue_name: str, venue_city: str, raw_home: str, home_team: str, espn_venue: dict = None) -> dict:
    """Sucht ein echtes QUERFORMAT-Stadionfoto (niemals ein Vereinswappen) + Name, Stadt & Kapazität."""
    v_obj = espn_venue if isinstance(espn_venue, dict) else {}
    known_st = TEAM_STADIUMS.get(home_team) or TEAM_STADIUMS.get(raw_home)

    final_name = v_obj.get("fullName") or venue_name or (known_st[0] if known_st else f"Heimstadion {home_team}")
    addr = v_obj.get("address") if isinstance(v_obj.get("address"), dict) else {}
    final_city = addr.get("city") or venue_city or (known_st[1] if known_st else "")
    capacity = v_obj.get("capacity") or (known_st[2] if known_st else "")

    image_url = ""
    espn_imgs = v_obj.get("images") or []
    if isinstance(espn_imgs, list) and espn_imgs:
        image_url = espn_imgs[0].get("href", "")

    stadium_keywords = (
        "stadium", "arena", "park", "stadion", "field", "ground", "camp",
        "bernabeu", "trafford", "anfield", "san siro", "stade", "estadio",
        "estádio", "stadio", "giuseppe meazza", "wankdorf", "letzigrund",
        "maradona", "olimpico", "princes", "metropolitano", "bridge", "dome",
        "sports city", "velodrome", "kuip", "luz", "dragao", "alvalade", "ibrox"
    )
    blocked_words = ("logo", "crest", "badge", "escudo", "wappen", "kit", "jersey", "flag", "map", ".svg")

    if not image_url:
        search_queries = []
        if final_name and not final_name.startswith("Heimstadion "):
            search_queries.append(final_name)
        if raw_home:
            clean_h = re.sub(r"\bKSA\b", "", raw_home, flags=re.IGNORECASE).strip()
            search_queries.append(f"{clean_h} stadium")

        for sq in search_queries:
            wiki_res = cached_get(
                "https://en.wikipedia.org/w/api.php",
                params={
                    "action": "query",
                    "generator": "search",
                    "gsrsearch": sq,
                    "gsrlimit": "6",
                    "prop": "pageimages",
                    "pithumbsize": "1280",
                    "format": "json",
                },
                ttl=86400,
            )
            pages = wiki_res.get("query", {}).get("pages", {}) if isinstance(wiki_res, dict) else {}
            ordered_pages = sorted(pages.values(), key=lambda x: x.get("index", 99))

            for page in ordered_pages:
                title_l = page.get("title", "").lower()
                thumb_obj = page.get("thumbnail", {})
                thumb = thumb_obj.get("source", "")
                w = thumb_obj.get("width", 0)
                h = thumb_obj.get("height", 0)
                if not thumb:
                    continue
                low_url = thumb.lower()
                if any(bw in low_url for bw in blocked_words):
                    continue
                if w and h and (w / max(h, 1)) < 1.2:
                    continue
                if any(kw in title_l for kw in stadium_keywords):
                    image_url = thumb
                    if final_name.startswith("Heimstadion "):
                        final_name = page.get("title", final_name)
                    break

            if image_url:
                break

    return {
        "name": final_name,
        "city": final_city,
        "capacity": str(capacity) if capacity else "",
        "image_url": image_url,
    }


# ==============================================================================
# DATENQUELLEN: ESPN (ALL-SOCCER + 37 LIGEN) + THESPORTSDB + THE ODDS API
# ==============================================================================

# ==============================================================================
# DATENQUELLEN: ESPN (SCHNELL & RATE-LIMIT-SICHER) + THE ODDS API
# ==============================================================================

def _parse_espn_events_list(events: list, default_slug: str = "", league_lookup: dict = None) -> list[dict]:
    now_ts = int(time.time()) + 60
    parsed = []
    league_lookup = league_lookup or {}

    for ev in events:
        status_state = ev.get("status", {}).get("type", {}).get("state", "")
        if status_state != "pre":
            continue

        ts = parse_iso_timestamp(ev.get("date", ""))
        if ts <= now_ts:
            continue

        season_slug = str(ev.get("season", {}).get("slug", ""))
        ev_name = str(ev.get("name", ""))
        comps = ev.get("competitions", [])
        if not comps:
            continue
        comp = comps[0]

        league_obj = ev.get("league") or comp.get("league") or {}
        slug = league_obj.get("slug") or default_slug

        # Falls slug bei soccer/all fehlt, aus UID extrahieren (z.B. s:600~l:2310~e:...)
        if (not slug or slug == "all") and comp.get("uid"):
            m_uid = re.search(r"~l:(\d+)", str(comp.get("uid")))
            if m_uid and m_uid.group(1) in league_lookup:
                slug, raw_lg_name = league_lookup[m_uid.group(1)]
            else:
                raw_lg_name = league_obj.get("name") or "International – Fussball"
        else:
            raw_lg_name = league_obj.get("name") or "International – Fussball"

        if slug in ESPN_MENS_LEAGUES:
            league_title, odds_key = ESPN_MENS_LEAGUES[slug]
        else:
            league_title = raw_lg_name
            odds_key = ""

        competitors = comp.get("competitors", [])
        home_c = next((c for c in competitors if c.get("homeAway") == "home"), None)
        away_c = next((c for c in competitors if c.get("homeAway") == "away"), None)
        if not home_c or not away_c:
            continue

        h_team_obj = home_c.get("team", {})
        a_team_obj = away_c.get("team", {})
        raw_home = h_team_obj.get("displayName", "")
        raw_away = a_team_obj.get("displayName", "")
        if not raw_home or not raw_away:
            continue

        if not is_mens_senior_match(f"{slug} {league_title} {season_slug} {ev_name}", raw_home, raw_away):
            continue

        de_home = to_german_team_name(raw_home)
        de_away = to_german_team_name(raw_away)
        h_logo = _extract_team_logo(h_team_obj)
        a_logo = _extract_team_logo(a_team_obj)
        h_col = _clean_hex_color(h_team_obj.get("color"), "#e11d48")
        a_col = _clean_hex_color(a_team_obj.get("color"), "#3b82f6")

        _register_team_branding(raw_home, de_home, h_logo, h_col)
        _register_team_branding(raw_away, de_away, a_logo, a_col)

        venue = comp.get("venue") or {}
        venue_name = venue.get("fullName", "")
        venue_city = venue.get("address", {}).get("city", "") if isinstance(venue.get("address"), dict) else ""
        if not venue_name and de_home in TEAM_STADIUMS:
            venue_name, venue_city, _ = TEAM_STADIUMS[de_home]

        h_rec = home_c.get("records", [{}])[0].get("summary", "") if home_c.get("records") else ""
        a_rec = away_c.get("records", [{}])[0].get("summary", "") if away_c.get("records") else ""
        h_form = home_c.get("form", "")
        a_form = away_c.get("form", "")

        leaders_info = []
        for c_item in (home_c, away_c):
            t_de = to_german_team_name(c_item.get("team", {}).get("displayName", ""))
            for ld in c_item.get("leaders", []):
                cat = ld.get("displayName", ld.get("name", ""))
                top_l = ld.get("leaders", [{}])[0] if ld.get("leaders") else {}
                ath = top_l.get("athlete", {}).get("displayName", "")
                val = top_l.get("displayValue", "")
                if ath and val:
                    leaders_info.append(f"{t_de} – {cat}: {ath} ({val})")

        parsed.append({
            "source": "espn",
            "event_id": str(ev.get("id", "")),
            "espn_slug": slug if slug != "all" else "",
            "odds_key": odds_key,
            "league": league_title,
            "raw_home": raw_home,
            "raw_away": raw_away,
            "home_team": de_home,
            "away_team": de_away,
            "home_logo": h_logo,
            "away_logo": a_logo,
            "home_color": h_col,
            "away_color": a_col,
            "venue_name": venue_name,
            "venue_city": venue_city,
            "timestamp": ts,
            "home_record": h_rec,
            "away_record": a_rec,
            "home_form": h_form,
            "away_form": a_form,
            "leaders": leaders_info,
        })

    return parsed


def _fetch_espn_scoreboard(slug: str, date_yyyymmdd: str = "") -> list[dict]:
    """Ruft ein ESPN-Scoreboard mit Browser-Header ab (verhindert Cloud-IP-Blocks)."""
    params = {}
    if date_yyyymmdd:
        params["dates"] = date_yyyymmdd
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Referer": "https://www.espn.com/",
    }
    data = cached_get(f"{ESPN_BASE}/{slug}/scoreboard", headers=headers, params=params, ttl=300)
    if not isinstance(data, dict):
        return []

    league_lookup = {}
    for lg in data.get("leagues", []):
        lg_id = str(lg.get("id", ""))
        lg_slug = str(lg.get("slug", ""))
        lg_name = str(lg.get("name", ""))
        if lg_id:
            league_lookup[lg_id] = (lg_slug, lg_name)

    events = data.get("events", [])
    return _parse_espn_events_list(events, default_slug=slug, league_lookup=league_lookup)


def fetch_odds_for_sport(sport_key: str, markets: str = "h2h,totals") -> list:
    global ODDS_API_QUOTA_EXHAUSTED
    if not ODDS_API_KEY or ODDS_API_QUOTA_EXHAUSTED:
        return []
    now_utc_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    params = {
        "apiKey": ODDS_API_KEY,
        "regions": "eu",
        "markets": markets,
        "oddsFormat": "decimal",
        "commenceTimeFrom": now_utc_iso,
    }
    url = f"https://api.the-odds-api.com/v4/sports/{sport_key}/odds"
    cache_key = (url, tuple(sorted(params.items())))
    now = time.time()
    if cache_key in API_CACHE and now - API_CACHE[cache_key][0] < 1800:
        res = API_CACHE[cache_key][1]
    else:
        try:
            r = HTTP_SESSION.get(url, params=params, timeout=8)
            if r.status_code in (401, 402):
                ODDS_API_QUOTA_EXHAUSTED = True
                return []
            if r.status_code != 200:
                return []
            res = r.json()
            if isinstance(res, list):
                API_CACHE[cache_key] = (now, res)
        except Exception:
            return []

    if not isinstance(res, list):
        return []
    now_ts = int(time.time()) + 60
    return [g for g in res if parse_iso_timestamp(g.get("commence_time", "")) > now_ts]


def _fetch_mens_games_from_odds_api() -> list[dict]:
    """Ergänzt bevorstehende Spiele über einen einzigen Odds-API-Call (falls Kontingent frei)."""
    if not ODDS_API_KEY or ODDS_API_QUOTA_EXHAUSTED:
        return []

    raw_games = fetch_odds_for_sport("upcoming", "h2h")
    results = []
    seen_ids = set()
    for og in raw_games:
        g_id = og.get("id", "")
        if g_id and g_id in seen_ids:
            continue
        if g_id:
            seen_ids.add(g_id)

        s_key = str(og.get("sport_key", ""))
        s_title = str(og.get("sport_title", "Fussball"))
        if not s_key.startswith("soccer_"):
            continue
        raw_home = og.get("home_team", "")
        raw_away = og.get("away_team", "")
        if not is_mens_senior_match(f"{s_key} {s_title}", raw_home, raw_away):
            continue

        ts = parse_iso_timestamp(og.get("commence_time", ""))
        if ts <= int(time.time()) + 60:
            continue

        de_league = ODDS_SPORT_TITLE_DE.get(s_key, s_title)
        de_home = to_german_team_name(raw_home)
        de_away = to_german_team_name(raw_away)
        v_name, v_city = ("", "")
        if de_home in TEAM_STADIUMS:
            v_name, v_city, _ = TEAM_STADIUMS[de_home]

        h_logo, h_col = _resolve_team_logo_and_color(raw_home, de_home, "", "#e11d48", allow_remote=False)
        a_logo, a_col = _resolve_team_logo_and_color(raw_away, de_away, "", "#3b82f6", allow_remote=False)

        results.append({
            "source": "odds_api",
            "event_id": "",
            "espn_slug": "",
            "odds_key": s_key,
            "league": de_league,
            "raw_home": raw_home,
            "raw_away": raw_away,
            "home_team": de_home,
            "away_team": de_away,
            "home_logo": h_logo,
            "away_logo": a_logo,
            "home_color": h_col,
            "away_color": a_col,
            "venue_name": v_name,
            "venue_city": v_city,
            "timestamp": ts,
            "home_record": "",
            "away_record": "",
            "home_form": "",
            "away_form": "",
            "leaders": [],
        })
    return results


def _enrich_missing_logos_fast(games: list[dict]) -> None:
    """Ergänzt fehlende Vereinswappen über ESPN-Teamkataloge + Wikimedia Commons."""
    _preload_espn_team_rosters()

    for g in games:
        if not g.get("home_logo"):
            logo, col = _resolve_team_logo_and_color(g["raw_home"], g["home_team"], "", g.get("home_color", "#e11d48"), allow_remote=False)
            if logo:
                g["home_logo"] = logo
                g["home_color"] = col
        if not g.get("away_logo"):
            logo, col = _resolve_team_logo_and_color(g["raw_away"], g["away_team"], "", g.get("away_color", "#3b82f6"), allow_remote=False)
            if logo:
                g["away_logo"] = logo
                g["away_color"] = col

    missing = [g for g in games if not g.get("home_logo") or not g.get("away_logo")]
    if not missing:
        return

    def fill_one(g):
        if not g.get("home_logo"):
            logo, col = _resolve_team_logo_and_color(g["raw_home"], g["home_team"], "", g.get("home_color", "#e11d48"), allow_remote=True)
            g["home_logo"] = logo
            g["home_color"] = col
        if not g.get("away_logo"):
            logo, col = _resolve_team_logo_and_color(g["raw_away"], g["away_team"], "", g.get("away_color", "#3b82f6"), allow_remote=True)
            g["away_logo"] = logo
            g["away_color"] = col

    with ThreadPoolExecutor(max_workers=6) as ex:
        list(ex.map(fill_one, missing[:40]))


def get_upcoming_matches_for_days(days_offsets: list[int]) -> list[dict]:
    """Ruft ESPN (all + Top-Slugs) mit wenigen gezielten Requests ab, damit keine Cloud-IP-Drosselung greift."""
    now_swiss = datetime.now(SWISS_TZ)
    target_dates = {(now_swiss + timedelta(days=o)).date() for o in days_offsets}
    query_offsets = sorted(set(days_offsets) | {max(days_offsets) + 1})

    combined = []
    seen = set()

    def add_game(g):
        g_date = datetime.fromtimestamp(g["timestamp"], tz=SWISS_TZ).date()
        if g_date not in target_dates:
            return
        key = f"{_team_dedup_token(g['raw_home'])}_{_team_dedup_token(g['raw_away'])}_{g['timestamp'] // 7200}"
        if key not in seen:
            seen.add(key)
            combined.append(g)

    priority_slugs = (
        "all",
        "uefa.champions",
        "uefa.europa",
        "uefa.europa.conf",
        "sui.1",
        "ger.1",
        "eng.1",
        "esp.1",
        "ita.1",
        "fra.1",
        "sau.1",
    )

    tasks = []
    with ThreadPoolExecutor(max_workers=6) as executor:
        tasks.append(executor.submit(_fetch_espn_scoreboard, "all", ""))
        for offset in query_offsets:
            d_espn = (now_swiss + timedelta(days=offset)).strftime("%Y%m%d")
            for slug in priority_slugs:
                tasks.append(executor.submit(_fetch_espn_scoreboard, slug, d_espn))

        for future in as_completed(tasks):
            try:
                for g in future.result():
                    add_game(g)
            except Exception:
                continue

    # Falls wenige Treffer: übrige Ligen mit kleiner Worker-Anzahl nachladen
    if len(combined) < 5:
        extra_slugs = [s for s in ESPN_MENS_LEAGUES if s not in priority_slugs]
        with ThreadPoolExecutor(max_workers=5) as executor:
            extra_tasks = []
            for offset in query_offsets:
                d_espn = (now_swiss + timedelta(days=offset)).strftime("%Y%m%d")
                for slug in extra_slugs:
                    extra_tasks.append(executor.submit(_fetch_espn_scoreboard, slug, d_espn))
            for future in as_completed(extra_tasks):
                try:
                    for g in future.result():
                        add_game(g)
                except Exception:
                    continue

    for g in _fetch_mens_games_from_odds_api():
        add_game(g)

    combined.sort(key=lambda x: x["timestamp"])
    _enrich_missing_logos_fast(combined)
    return combined


def _fetch_single_espn_league(slug: str, date_yyyymmdd: str = "") -> list[dict]:
    params = {"limit": "500"} if slug == "all" else {}
    if date_yyyymmdd:
        params["dates"] = date_yyyymmdd
    data = cached_get(f"{ESPN_BASE}/{slug}/scoreboard", params=params)
    events = data.get("events", []) if isinstance(data, dict) else []
    return _parse_espn_events_list(events, default_slug=slug)


def _fetch_sportsdb_day(date_yyyy_mm_dd: str) -> list[dict]:
    """Holt bevorstehende Männer-Fussballspiele eines Tages über TheSportsDB."""
    data = cached_get(
        "https://www.thesportsdb.com/api/v1/json/3/eventsday.php",
        params={"d": date_yyyy_mm_dd, "s": "Soccer"},
        ttl=900,
    )
    events = data.get("events") if isinstance(data, dict) else None
    if not isinstance(events, list):
        return []

    now_ts = int(time.time()) + 120
    results = []
    finished_statuses = {"match finished", "ft", "aet", "pen", "postponed", "cancelled", "abandoned"}

    for ev in events:
        status_l = str(ev.get("strStatus") or "").lower().strip()
        if status_l in finished_statuses:
            continue

        raw_home = str(ev.get("strHomeTeam") or "").strip()
        raw_away = str(ev.get("strAwayTeam") or "").strip()
        raw_league = str(ev.get("strLeague") or "Fussball").strip()
        if not raw_home or not raw_away:
            continue

        if not is_mens_senior_match(raw_league, raw_home, raw_away):
            continue

        ts = 0
        str_ts = str(ev.get("strTimestamp") or "").strip()
        if str_ts:
            if not str_ts.endswith("Z") and "+" not in str_ts:
                str_ts += "Z"
            ts = parse_iso_timestamp(str_ts)
        if ts == 0:
            d_part = str(ev.get("dateEvent") or "").strip()
            t_part = str(ev.get("strTime") or "").strip()
            if d_part and t_part:
                ts = parse_iso_timestamp(f"{d_part}T{t_part}Z")

        if ts <= now_ts:
            continue

        if raw_league in SPORTSDB_LEAGUE_DE:
            de_league, odds_key = SPORTSDB_LEAGUE_DE[raw_league]
        else:
            de_league = raw_league
            odds_key = ""

        de_home = to_german_team_name(raw_home)
        de_away = to_german_team_name(raw_away)

        h_badge = str(ev.get("strHomeTeamBadge") or "").strip()
        a_badge = str(ev.get("strAwayTeamBadge") or "").strip()
        h_logo, h_col = _resolve_team_logo_and_color(raw_home, de_home, h_badge, "#e11d48", allow_remote=False)
        a_logo, a_col = _resolve_team_logo_and_color(raw_away, de_away, a_badge, "#3b82f6", allow_remote=False)

        v_name = str(ev.get("strVenue") or "").strip()
        v_city = ""
        if not v_name and de_home in TEAM_STADIUMS:
            v_name, v_city, _ = TEAM_STADIUMS[de_home]

        results.append({
            "source": "sportsdb",
            "event_id": "",
            "espn_slug": "",
            "odds_key": odds_key,
            "league": de_league,
            "raw_home": raw_home,
            "raw_away": raw_away,
            "home_team": de_home,
            "away_team": de_away,
            "home_logo": h_logo,
            "away_logo": a_logo,
            "home_color": h_col,
            "away_color": a_col,
            "venue_name": v_name,
            "venue_city": v_city,
            "timestamp": ts,
            "home_record": "",
            "away_record": "",
            "home_form": "",
            "away_form": "",
            "leaders": [],
        })

    return results


def fetch_odds_for_sport(sport_key: str, markets: str = "h2h,totals") -> list:
    global ODDS_API_QUOTA_EXHAUSTED
    if not ODDS_API_KEY or ODDS_API_QUOTA_EXHAUSTED:
        return []
    now_utc_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    params = {
        "apiKey": ODDS_API_KEY,
        "regions": "eu",
        "markets": markets,
        "oddsFormat": "decimal",
        "commenceTimeFrom": now_utc_iso,
    }
    url = f"https://api.the-odds-api.com/v4/sports/{sport_key}/odds"
    cache_key = (url, tuple(sorted(params.items())))
    now = time.time()
    if cache_key in API_CACHE and now - API_CACHE[cache_key][0] < 1800:
        res = API_CACHE[cache_key][1]
    else:
        try:
            r = HTTP_SESSION.get(url, params=params, timeout=8)
            if r.status_code in (401, 402):
                ODDS_API_QUOTA_EXHAUSTED = True
                return []
            if r.status_code != 200:
                return []
            res = r.json()
            if isinstance(res, list):
                API_CACHE[cache_key] = (now, res)
        except Exception:
            return []

    if not isinstance(res, list):
        return []
    now_ts = int(time.time()) + 120
    return [g for g in res if parse_iso_timestamp(g.get("commence_time", "")) > now_ts]


def _fetch_mens_games_from_odds_api() -> list[dict]:
    """Ergänzt bevorstehende Spiele über The Odds API (30-Minuten-Cache)."""
    if not ODDS_API_KEY or ODDS_API_QUOTA_EXHAUSTED:
        return []

    raw_games = []
    with ThreadPoolExecutor(max_workers=6) as executor:
        futures = [executor.submit(fetch_odds_for_sport, sk, "h2h") for sk in PRIORITY_ODDS_LEAGUES]
        for f in as_completed(futures):
            try:
                raw_games.extend(f.result())
            except Exception:
                continue

    results = []
    seen_ids = set()
    for og in raw_games:
        g_id = og.get("id", "")
        if g_id and g_id in seen_ids:
            continue
        if g_id:
            seen_ids.add(g_id)

        s_key = str(og.get("sport_key", ""))
        s_title = str(og.get("sport_title", "Fussball"))
        if not s_key.startswith("soccer_"):
            continue
        raw_home = og.get("home_team", "")
        raw_away = og.get("away_team", "")
        if not is_mens_senior_match(f"{s_key} {s_title}", raw_home, raw_away):
            continue

        ts = parse_iso_timestamp(og.get("commence_time", ""))
        if ts <= int(time.time()) + 120:
            continue

        de_league = ODDS_SPORT_TITLE_DE.get(s_key, s_title)
        de_home = to_german_team_name(raw_home)
        de_away = to_german_team_name(raw_away)
        v_name, v_city = ("", "")
        if de_home in TEAM_STADIUMS:
            v_name, v_city, _ = TEAM_STADIUMS[de_home]

        h_logo, h_col = _resolve_team_logo_and_color(raw_home, de_home, "", "#e11d48", allow_remote=False)
        a_logo, a_col = _resolve_team_logo_and_color(raw_away, de_away, "", "#3b82f6", allow_remote=False)

        results.append({
            "source": "odds_api",
            "event_id": "",
            "espn_slug": "",
            "odds_key": s_key,
            "league": de_league,
            "raw_home": raw_home,
            "raw_away": raw_away,
            "home_team": de_home,
            "away_team": de_away,
            "home_logo": h_logo,
            "away_logo": a_logo,
            "home_color": h_col,
            "away_color": a_col,
            "venue_name": v_name,
            "venue_city": v_city,
            "timestamp": ts,
            "home_record": "",
            "away_record": "",
            "home_form": "",
            "away_form": "",
            "leaders": [],
        })
    return results


def _enrich_missing_logos_fast(games: list[dict]) -> None:
    """Ergänzt fehlende Vereinswappen über ESPN-Teamkataloge + Wikimedia Commons."""
    _preload_espn_team_rosters()

    for g in games:
        if not g.get("home_logo"):
            logo, col = _resolve_team_logo_and_color(g["raw_home"], g["home_team"], "", g.get("home_color", "#e11d48"), allow_remote=False)
            if logo:
                g["home_logo"] = logo
                g["home_color"] = col
        if not g.get("away_logo"):
            logo, col = _resolve_team_logo_and_color(g["raw_away"], g["away_team"], "", g.get("away_color", "#3b82f6"), allow_remote=False)
            if logo:
                g["away_logo"] = logo
                g["away_color"] = col

    missing = [g for g in games if not g.get("home_logo") or not g.get("away_logo")]
    if not missing:
        return

    def fill_one(g):
        if not g.get("home_logo"):
            logo, col = _resolve_team_logo_and_color(g["raw_home"], g["home_team"], "", g.get("home_color", "#e11d48"), allow_remote=True)
            g["home_logo"] = logo
            g["home_color"] = col
        if not g.get("away_logo"):
            logo, col = _resolve_team_logo_and_color(g["raw_away"], g["away_team"], "", g.get("away_color", "#3b82f6"), allow_remote=True)
            g["away_logo"] = logo
            g["away_color"] = col

    with ThreadPoolExecutor(max_workers=8) as ex:
        list(ex.map(fill_one, missing[:50]))


def get_upcoming_matches_for_days(days_offsets: list[int]) -> list[dict]:
    """Lädt bevorstehende Männer-Spiele über ESPN & TheSportsDB mit Fallback auf kommende Tage."""
    now_swiss = datetime.now(SWISS_TZ)
    combined = []
    seen = set()

    def add_game(g):
        key = f"{_team_dedup_token(g['raw_home'])}_{_team_dedup_token(g['raw_away'])}_{g['timestamp'] // 7200}"
        if key not in seen:
            seen.add(key)
            combined.append(g)

    def load_for_offsets(offsets_to_check):
        target_dates = {(now_swiss + timedelta(days=o)).date() for o in offsets_to_check}
        query_offsets = sorted(set(offsets_to_check) | {max(offsets_to_check) + 1})
        priority_slugs = (
            "all",
            "uefa.champions",
            "uefa.europa",
            "uefa.europa.conf",
            "sui.1",
            "ger.1",
            "eng.1",
            "esp.1",
            "ita.1",
            "fra.1",
            "sau.1",
        )

        tasks = []
        with ThreadPoolExecutor(max_workers=6) as executor:
            tasks.append(executor.submit(_fetch_espn_scoreboard, "all", ""))
            for offset in query_offsets:
                dt = now_swiss + timedelta(days=offset)
                d_espn = dt.strftime("%Y%m%d")
                d_sdb = dt.strftime("%Y-%m-%d")
                tasks.append(executor.submit(_fetch_espn_scoreboard, "all", d_espn))
                tasks.append(executor.submit(_fetch_sportsdb_day, d_sdb))
                for slug in priority_slugs:
                    tasks.append(executor.submit(_fetch_espn_scoreboard, slug, d_espn))

            for future in as_completed(tasks):
                try:
                    for g in future.result():
                        g_date = datetime.fromtimestamp(g["timestamp"], tz=SWISS_TZ).date()
                        if g_date in target_dates:
                            add_game(g)
                except Exception as e:
                    print(f"[Match-Fetch Fehler]: {e}")

        for g in _fetch_mens_games_from_odds_api():
            g_date = datetime.fromtimestamp(g["timestamp"], tz=SWISS_TZ).date()
            if g_date in target_dates:
                add_game(g)

    # 1. Gewünschte Tage laden
    load_for_offsets(days_offsets)

    # 2. Falls heute nichts mehr offen ist, automatisch auf die nächsten 2 Tage erweitern
    if not combined and days_offsets == [0]:
        load_for_offsets([1, 2])

    combined.sort(key=lambda x: x["timestamp"])
    _enrich_missing_logos_fast(combined)
    return combined


def fetch_espn_standings_summary(slug: str, raw_home: str, raw_away: str) -> tuple[str, str]:
    if not slug or slug == "all":
        return "", ""
    data = cached_get(f"{ESPN_STANDINGS_BASE}/{slug}/standings", ttl=3600)
    if not isinstance(data, dict):
        return "", ""

    home_info = ""
    away_info = ""
    h_kw = raw_home.split()[0].lower()
    a_kw = raw_away.split()[0].lower()

    def scan_entries(entries):
        nonlocal home_info, away_info
        for entry in entries:
            t_name = entry.get("team", {}).get("displayName", "").lower()
            stats_map = {s.get("name"): s.get("displayValue", s.get("value", "")) for s in entry.get("stats", [])}
            summary_txt = (
                f"Platz {stats_map.get('rank', '?')} | {stats_map.get('gamesPlayed', '?')} Sp. "
                f"({stats_map.get('wins', '?')}S-{stats_map.get('ties', '?')}U-{stats_map.get('losses', '?')}N) | "
                f"Tore {stats_map.get('pointsFor', '?')}:{stats_map.get('pointsAgainst', '?')} | "
                f"Punkte: {stats_map.get('points', '?')}"
            )
            if not home_info and (raw_home.lower() in t_name or h_kw in t_name):
                home_info = summary_txt
            if not away_info and (raw_away.lower() in t_name or a_kw in t_name):
                away_info = summary_txt

    for child in data.get("children", []):
        entries = child.get("standings", {}).get("entries", [])
        scan_entries(entries)
    if not home_info and not away_info and data.get("standings"):
        scan_entries(data.get("standings", {}).get("entries", []))

    return home_info, away_info


def fetch_espn_match_details(slug: str, event_id: str) -> dict:
    if not slug or slug == "all" or not event_id:
        return {}
    data = cached_get(f"{ESPN_BASE}/{slug}/summary", params={"event": event_id}, ttl=900)
    if not isinstance(data, dict):
        return {}

    rosters = {}
    for r_team in data.get("rosters", []):
        t_name = r_team.get("team", {}).get("displayName", "")
        players = []
        for ath in r_team.get("roster", [])[:18]:
            a_obj = ath.get("athlete", {})
            p_name = a_obj.get("displayName", "")
            pos = ath.get("position", {}).get("abbreviation", "")
            if p_name and pos != "G":
                players.append(f"{p_name} ({pos})")
        if t_name and players:
            rosters[t_name] = players

    injuries = []
    for inj_team in data.get("injuries", []):
        t_de = to_german_team_name(inj_team.get("team", {}).get("displayName", ""))
        for item in inj_team.get("injuries", [])[:5]:
            p_name = item.get("athlete", {}).get("displayName", "")
            status = item.get("status", "Fraglich")
            if p_name:
                injuries.append(f"{p_name} ({t_de}: {status})")

    venue_info = data.get("gameInfo", {}).get("venue", {})
    return {"rosters": rosters, "injuries": injuries, "venue": venue_info}


# ==============================================================================
# KERNFUNKTIONEN FÜR DISCORD-BEFEHLE & WEB-APP
# ==============================================================================

def fetch_today_matches(filter_query: str = None) -> list[str]:
    today_date = datetime.now(SWISS_TZ).date()
    games = get_upcoming_matches_for_days([0])
    search_term = normalize_filter_term(filter_query)

    grouped = {}
    for g in games:
        ts = g["timestamp"]
        if datetime.fromtimestamp(ts, tz=SWISS_TZ).date() != today_date:
            continue

        searchable = f"{g['league']} {g['raw_home']} {g['home_team']} {g['raw_away']} {g['away_team']}".lower()
        if search_term and search_term not in searchable:
            continue

        kickoff = format_swiss_time(ts, include_date=False)
        grouped.setdefault(g["league"], []).append((ts, f"• **{kickoff}** | {g['home_team']} vs. {g['away_team']}"))

    if not grouped:
        return []

    chunks = []
    current_chunk = ""
    for league_header in sorted(grouped.keys()):
        league_games = sorted(grouped[league_header], key=lambda x: x[0])
        block = f"\n**🏆 {league_header}**\n" + "\n".join(x[1] for x in league_games) + "\n"

        if len(current_chunk) + len(block) > 3600:
            if current_chunk:
                chunks.append(current_chunk.strip())
            current_chunk = block
        else:
            current_chunk += block

    if current_chunk.strip():
        chunks.append(current_chunk.strip())

    return chunks


def fetch_match_data(team_query: str):
    q_lower = team_query.lower().strip()

    matched_game = None
    for day_batch in ([0, 1], [2, 3, 4]):
        upcoming_batch = get_upcoming_matches_for_days(day_batch)
        for g in upcoming_batch:
            haystack = f"{g['raw_home']} {g['home_team']} {g['raw_away']} {g['away_team']}".lower()
            if q_lower in haystack:
                matched_game = g
                break
        if matched_game:
            break

    if not matched_game:
        return None, f"Kein bevorstehendes Männer-Spiel für **{team_query}** in den nächsten Tagen gefunden."

    sport_key = matched_game["odds_key"] or "upcoming"
    with ThreadPoolExecutor(max_workers=3) as executor:
        f_standings = executor.submit(
            fetch_espn_standings_summary,
            matched_game["espn_slug"],
            matched_game["raw_home"],
            matched_game["raw_away"],
        )
        f_details = executor.submit(
            fetch_espn_match_details,
            matched_game["espn_slug"],
            matched_game["event_id"],
        )
        f_odds = executor.submit(fetch_odds_for_sport, sport_key, "h2h,totals")

        home_table, away_table = f_standings.result()
        details = f_details.result()
        odds_res = f_odds.result()

    if not odds_res and sport_key != "upcoming":
        odds_res = fetch_odds_for_sport("upcoming", "h2h,totals")

    stadium = fetch_stadium_media(
        matched_game.get("venue_name", ""),
        matched_game.get("venue_city", ""),
        matched_game["raw_home"],
        matched_game["home_team"],
        details.get("venue"),
    )

    home_logo, home_color = _resolve_team_logo_and_color(
        matched_game["raw_home"],
        matched_game["home_team"],
        matched_game.get("home_logo", ""),
        matched_game.get("home_color", "#e11d48"),
        allow_remote=True,
    )
    away_logo, away_color = _resolve_team_logo_and_color(
        matched_game["raw_away"],
        matched_game["away_team"],
        matched_game.get("away_logo", ""),
        matched_game.get("away_color", "#3b82f6"),
        allow_remote=True,
    )

    best_odds = {"1": 0.0, "X": 0.0, "2": 0.0}
    totals_odds = {"line": 2.5, "over": 0.0, "under": 0.0}
    h_kw = matched_game["raw_home"].split()[0].lower()
    a_kw = matched_game["raw_away"].split()[0].lower()

    for game in odds_res:
        g_home = game.get("home_team", "").lower()
        g_away = game.get("away_team", "").lower()
        if h_kw in g_home or a_kw in g_away:
            for bookie in game.get("bookmakers", []):
                for market in bookie.get("markets", []):
                    if market["key"] == "h2h":
                        for outcome in market["outcomes"]:
                            name = outcome["name"].lower()
                            price = float(outcome["price"])
                            if name == "draw":
                                best_odds["X"] = max(best_odds["X"], price)
                            elif h_kw in name:
                                best_odds["1"] = max(best_odds["1"], price)
                            elif a_kw in name:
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

    rosters = details.get("rosters", {})
    home_roster = rosters.get(matched_game["raw_home"], [])
    away_roster = rosters.get(matched_game["raw_away"], [])

    payload = {
        "match": f"{matched_game['home_team']} vs. {matched_game['away_team']}",
        "home_team": matched_game["home_team"],
        "away_team": matched_game["away_team"],
        "home_logo": home_logo,
        "away_logo": away_logo,
        "home_color": home_color,
        "away_color": away_color,
        "stadium": stadium,
        "league": matched_game["league"],
        "kickoff": format_swiss_time(matched_game["timestamp"], include_date=True) + " Uhr",
        "home_table": home_table or f"Bilanz: {matched_game['home_record'] or 'k.A.'}",
        "away_table": away_table or f"Bilanz: {matched_game['away_record'] or 'k.A.'}",
        "home_form": matched_game["home_form"] or "k.A.",
        "away_form": matched_game["away_form"] or "k.A.",
        "leaders": matched_game["leaders"],
        "home_roster": home_roster,
        "away_roster": away_roster,
        "injuries": details.get("injuries", []),
        "best_odds": best_odds,
        "totals_odds": totals_odds,
    }
    return payload, None


def run_gemini(prompt: str) -> str:
    """Aktuelle Gemini-Flash-Modelle mit automatischer Modell-Erkennung als Fallback."""
    models_to_try = [
        "gemini-3-flash-preview",
        "gemini-3.1-flash-lite-preview",
        "gemini-2.5-flash",
        "gemini-3.5-flash",
        "gemini-3.5-flash-lite",
    ]
    last_error = ""
    gen_config = types.GenerateContentConfig(temperature=0.4)

    def try_models(model_list):
        nonlocal last_error
        for model_name in model_list:
            for _ in range(2):
                try:
                    response = ai_client.models.generate_content(
                        model=model_name,
                        contents=prompt,
                        config=gen_config,
                    )
                    if response and response.text:
                        return response.text.strip()
                except Exception as e:
                    last_error = str(e)
                    print(f"[Gemini Fehler mit {model_name}]: {last_error}")
                    if "503" in last_error or "UNAVAILABLE" in last_error:
                        time.sleep(2)
                        continue
                    break
        return None

    result = try_models(models_to_try)
    if result:
        return result

    try:
        dynamic_models = []
        for m in ai_client.models.list():
            m_name = getattr(m, "name", "") or ""
            actions = getattr(m, "supported_actions", []) or []
            low = m_name.lower()
            if (
                "gemini" in low
                and "flash" in low
                and not any(x in low for x in ("embedding", "tts", "image", "audio", "live"))
                and (not actions or "generateContent" in actions)
            ):
                clean_name = m_name.replace("models/", "")
                if clean_name not in models_to_try:
                    dynamic_models.append(clean_name)

        if dynamic_models:
            result = try_models(dynamic_models[:4])
            if result:
                return result
    except Exception as e:
        last_error = str(e)

    return f"⚠️ KI-Antwort hat zu lange gedauert oder Server ist ausgelastet. Bitte nochmal testen.\n*(Details: {last_error[:140]})*"


def generate_ai_analysis(data: dict) -> tuple[str, str, str, str]:
    prompt = f"""
Du bist der weltbeste, kompromissloseste Sportwetten-Kritiker und Syndikats-Analyst für **Sporttip (Swisslos, Deutschschweiz)**.
Du kennst JEDEN einzelnen Wettmarkt auf Sporttip auswendig und nennst ausschliesslich die **deutschen Sporttip-Teamnamen** sowie die **exakten deutschen Sporttip-Marktbezeichnungen**.

Spiel: {data['match']} ({data['league']})
Team 1 (Heim): {data['home_team']}
Team 2 (Gast): {data['away_team']}
Anstoss: {data['kickoff']}
Beste Markt-Quoten (1 / X / 2): {data['best_odds']} (0.0 = noch keine Quote verfügbar)
Over/Under Tore Quoten: {data['totals_odds']}

DATEN TEAM 1 ({data['home_team']}):
Tabelle & Tore: {data['home_table']} | Aktuelle Form: {data['home_form']}
Kader-Feldspieler: {data['home_roster'] if data['home_roster'] else 'Aktueller Männer-Profikader'}

DATEN TEAM 2 ({data['away_team']}):
Tabelle & Tore: {data['away_table']} | Aktuelle Form: {data['away_form']}
Kader-Feldspieler: {data['away_roster'] if data['away_roster'] else 'Aktueller Männer-Profikader'}

TOP-SCORER / LEADERS: {data['leaders'] if data['leaders'] else 'Keine separaten Leader-Tags'}
VERLETZUNGEN / AUSFÄLLE: {data['injuries'] if data['injuries'] else 'Keine gemeldet'}

EXAKTE DEUTSCHE SPORTTIP-MÄRKTE (SWISSLOS):
- **Haupt- & Absicherungsmärkte:** `Endergebnis` (1/X/2), `Endergebnis - Vorzeitige Auszahlung (2up)`, `Doppelte Chance` (1X/X2/12), `2-Weg (bei Unentschieden Einsatz zurück)`, `Handicap` / `2-Weg Handicap`
- **Tore & Beide Teams:** `Over/Under Tore` (Over/Under 1.5, 2.5, 3.5), `Erzielen beide Teams ein Tor?` (Ja/Nein), `Beide Teams erzielen ein Tor + Over/Under 2.5`, `Team 1 - Over/Under Tore` ({data['home_team']}), `Team 2 - Over/Under Tore` ({data['away_team']})
- **Kombi-Märkte:** `1-X-2 und Over/Under 1.5`, `1-X-2 und Over/Under 2.5`, `1-X-2 und beide Teams erzielen ein Tor`, `Doppelte Chance und Over/Under 1.5`, `Doppelte Chance und Over/Under 2.5`, `Doppelte Chance und beide Teams erzielen ein Tor`
- **Zu-Null & Halbzeit:** `Team 1 ohne Gegentor`, `Team 2 ohne Gegentor`, `Gewinnt Team 1 zu Null?`, `Gewinnt Team 2 zu Null?`, `Gewinnt Team 1 mindestens eine Halbzeit?`, `Gewinnt Team 2 mindestens eine Halbzeit?`, `Wer gewinnt die 1. Halbzeit?`, `1. Halbzeit - Over/Under Tore`
- **Spieler-Märkte:** `Spieler erzielt ein Tor` und `Spieler Torvorlagen`
*(KEINE Eckbälle und KEINE Karten vorschlagen!)*

Antworte in VIER klar getrennten Blöcken, getrennt durch exakt diese Trennlinien:
===WETTSCHEIN===
===TORE_SPIELER===
===VORLAGEN_SPIELER===

Block 1 (Gnadenloser Kritiker-Check & Quoten-Analyse, maximal 1900 Zeichen):
🏠 **{data['home_team']} (Team 1 – Heim):**
• Kritischer Check zu Tabellenstand, Form, Torverhältnis und Ausfällen (2-3 scharfe Sätze).

✈️ **{data['away_team']} (Team 2 – Auswärts):**
• Kritischer Check zu Tabellenstand, Form, Torverhältnis und Ausfällen (2-3 scharfe Sätze).

🔍 **Kritiker-Urteil & Value-Check:**
• Wo liegt die Falle in diesem Spiel? Vergleich der impliziten Quoten-Wahrscheinlichkeit (1 / Quote * 100) mit der sportlichen Realität.

===WETTSCHEIN===

Block 2 (Die 3 besten Sporttip-Märkte für dieses Spiel, maximal 950 Zeichen):
1️⃣ **[Exakter Sporttip-Markt]:** **[Konkreter Tipp mit deutschem Teamnamen]** *(Risiko: Niedrig/Mittel/Hoch)*
• **Erklärung & Wieso:** [Kurze Erklärung der Wettart + Begründung]

2️⃣ **[Exakter Sporttip-Markt]:** **[Konkreter Tipp]**
• **Erklärung & Wieso:** [Bedeutung + Tor-/Gegentor-Begründung]

3️⃣ **[Exakter Sporttip-Spezialmarkt]:** **[Konkreter Tipp mit deutschem Teamnamen]**
• **Erklärung & Wieso:** [Warum dieser Kombi-/Halbzeit-Markt auf Sporttip den besten Value liefert]

===TORE_SPIELER===

Block 3 (Sporttip-Markt «Spieler erzielt ein Tor» – 3 fitte Männer-Profis, maximal 900 Zeichen):
1. **[Spielername]** (*[Deutscher Teamname]*) – **[🟢 Eher sicher / 🟡 Mittel / 🔴 Eher unsicher]** *(~XX%)*
   • *Wieso:* [Torgefahr, Elfmeter/Standards, Rolle im Team & gegnerische Abwehr]
2. **[Spielername 2]** (*[Deutscher Teamname]*) – **[🟢 Eher sicher / 🟡 Mittel / 🔴 Eher unsicher]** *(~XX%)*
   • *Wieso:* [1 kurzer Satz Begründung]
3. **[Spielername 3]** (*[Deutscher Teamname]*) – **[🟢 Eher sicher / 🟡 Mittel / 🔴 Eher unsicher]** *(~XX%)*
   • *Wieso:* [1 kurzer Satz Begründung]

===VORLAGEN_SPIELER===

Block 4 (Sporttip-Markt «Spieler Torvorlagen» – 3 fitte Männer-Profis, maximal 900 Zeichen):
1. **[Spielername]** (*[Deutscher Teamname]*) – **[🟢 Eher sicher / 🟡 Mittel / 🔴 Eher unsicher]** *(~XX%)*
   • *Wieso:* [Spielmacher-Rolle, Flanken/Standards & Assist-Risiko]
2. **[Spielername 2]** (*[Deutscher Teamname]*) – **[🟢 Eher sicher / 🟡 Mittel / 🔴 Eher unsicher]** *(~XX%)*
   • *Wieso:* [1 kurzer Satz Begründung]
3. **[Spielername 3]** (*[Deutscher Teamname]*) – **[🟢 Eher sicher / 🟡 Mittel / 🔴 Eher unsicher]** *(~XX%)*
   • *Wieso:* [1 kurzer Satz Begründung]

Verzichte auf Floskeln oder Gewinngarantien.
"""
    text = run_gemini(prompt)
    if "===WETTSCHEIN===" in text and "===TORE_SPIELER===" in text and "===VORLAGEN_SPIELER===" in text:
        part1, rest1 = text.split("===WETTSCHEIN===", 1)
        part2, rest2 = rest1.split("===TORE_SPIELER===", 1)
        part3, part4 = rest2.split("===VORLAGEN_SPIELER===", 1)
        return part1.strip(), part2.strip(), part3.strip(), part4.strip()
    return text.strip(), "Siehe Analyse oben.", "Siehe Analyse oben.", "Siehe Analyse oben."


def build_kombi_ticket(count: int, league_filter: str = None, goals_only: bool = False, time_filter: dict = None) -> tuple[str, int]:
    search_term = normalize_filter_term(league_filter)

    initial_days = [0, 1] if search_term else [0]
    all_games = get_upcoming_matches_for_days(initial_days)

    def filter_games(game_list):
        matched = []
        for g in game_list:
            if time_filter and not matches_time_filter(g["timestamp"], time_filter):
                continue
            searchable = f"{g['league']} {g['raw_home']} {g['home_team']} {g['raw_away']} {g['away_team']}".lower()
            if search_term and search_term not in searchable:
                continue
            matched.append(g)
        return matched

    matching_games = filter_games(all_games)
    if len(matching_games) < count:
        all_games = get_upcoming_matches_for_days([0, 1, 2])
        matching_games = filter_games(all_games)

    if not matching_games:
        filter_parts = []
        if time_filter:
            filter_parts.append(f"**{time_filter['label']}**")
        if league_filter:
            filter_parts.append(f"**{league_filter}**")
        if filter_parts:
            return f"In den nächsten 3 Tagen wurden keine bevorstehenden Männer-Spiele für {' in '.join(filter_parts)} gefunden.", 0
        return "Aktuell stehen keine bevorstehenden Spiele für eine Kombi an.", 0

    active_odds_keys = list({g["odds_key"] for g in matching_games if g["odds_key"]})[:4] + ["upcoming"]
    all_odds_games = []
    with ThreadPoolExecutor(max_workers=5) as executor:
        futures = [executor.submit(fetch_odds_for_sport, s_key, "h2h,totals") for s_key in active_odds_keys]
        for f in as_completed(futures):
            all_odds_games.extend(f.result())

    candidates_with_odds = []
    candidates_without_odds = []

    for g in matching_games:
        h_kw = g["raw_home"].split()[0].lower()
        a_kw = g["raw_away"].split()[0].lower()

        matched_odds = None
        for og in all_odds_games:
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

        entry = {
            "ts": g["timestamp"],
            "match": f"{g['home_team']} vs. {g['away_team']}",
            "league": g["league"],
            "kickoff": format_swiss_time(g["timestamp"], include_date=True),
            "home_record": g["home_record"],
            "away_record": g["away_record"],
            "home_form": g["home_form"],
            "away_form": g["away_form"],
            "odds": matched_odds,
        }
        if matched_odds:
            candidates_with_odds.append(entry)
        else:
            candidates_without_odds.append(entry)

    candidates = candidates_with_odds + candidates_without_odds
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

    shortlist = candidates[:min(actual_count + 4, 22)]

    enriched_list = []
    for c in shortlist:
        if c["odds"]:
            o = c["odds"]
            odds_info = f"1/X/2: {o['1']} / {o['X']} / {o['2']} | Over {o['line']}: {o['over']} / Under {o['line']}: {o['under']}"
        else:
            odds_info = "Quoten: Aus Statistik/Stärkeverhältnis ableiten"

        stats_info = f"Bilanz Heim: {c['home_record'] or '?'} (Form: {c['home_form'] or '?'}) | Bilanz Gast: {c['away_record'] or '?'} (Form: {c['away_form'] or '?'})"
        enriched_list.append(f"- {c['kickoff']} | {c['match']} ({c['league']}) | {odds_info} | {stats_info}")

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
    if not ODDS_API_KEY:
        return "⚠️ `ODDS_API_KEY` fehlt in den Umgebungsvariablen."
    if ODDS_API_QUOTA_EXHAUSTED:
        return "⚠️ Das kostenlose Monatskontingent von The Odds API (500 Anfragen) ist aktuell erschöpft."

    sport_keys = (
        "upcoming",
        "soccer_uefa_champs_league",
        "soccer_uefa_europa_league",
        "soccer_uefa_europa_conference_league",
        "soccer_epl",
        "soccer_germany_bundesliga",
        "soccer_italy_serie_a",
        "soccer_spain_la_liga",
        "soccer_switzerland_superleague",
    )
    all_odds_games = []
    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = [executor.submit(fetch_odds_for_sport, s_key, "h2h") for s_key in sport_keys]
        for f in as_completed(futures):
            all_odds_games.extend(f.result())

    value_spots = []
    seen_ids = set()

    for game in all_odds_games:
        g_id = game.get("id", "")
        if g_id and g_id in seen_ids:
            continue
        if g_id:
            seen_ids.add(g_id)

        s_key = str(game.get("sport_key", ""))
        s_title = str(game.get("sport_title", ""))
        if not s_key.startswith("soccer_"):
            continue

        raw_home = game.get("home_team", "")
        raw_away = game.get("away_team", "")
        if not is_mens_senior_match(f"{s_key} {s_title}", raw_home, raw_away):
            continue

        de_home = to_german_team_name(raw_home)
        de_away = to_german_team_name(raw_away)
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


# ==============================================================================
# DISCORD BOT BEFEHLE
# ==============================================================================

@bot.event
async def on_ready():
    print(f"Eingeloggt als {bot.user} – Sporttip-Bot (37 Männer-Ligen + SportsDB + Odds API) ist bereit!")


@bot.command(name="hilfe", aliases=["befehle", "commands", "info", "help"])
async def hilfe(ctx):
    embed = discord.Embed(
        title="📋 Alle Befehle – Sporttip Profi-Kritiker-Bot (Deutsch)",
        description="Durchsucht direkt **37 verifizierte Männer-Ligen + TheSportsDB + The Odds API** (keine Frauen-/Jugendspiele) und zeigt nur **bevorstehende Spiele**:",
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
            "• **`!analyse <Teamname>`** → Analysiert das nächste bevorstehende Männer-Spiel und wählt aus allen Sporttip-Märkten (*Endergebnis 2up*, *2-Weg*, *Doppelte Chance*, *Over/Under Tore*, *1-X-2 + Over/Under*, *Spieler erzielt ein Tor*, *Spieler Torvorlagen*) die besten Tipps.\n"
            "• *Beispiele:* `!analyse FC Barcelona`, `!analyse Bayern München`, `!analyse FC Arsenal`, `!analyse FC Basel`"
        ),
        inline=False
    )
    embed.add_field(
        name="🎟️ 3. Kombi-Generator (nach Uhrzeit, Liga & Wettart filterbar)",
        value=(
            "• **`!kombi <Anzahl>`** → Baut eine gemischte Kombi aus allen Sporttip-Märkten.\n"
            "• **`!kombi <Anzahl> <Uhrzeit>`** → Nur Spiele zu dieser Anstosszeit (z. B. `!kombi 4 18:45`, `!kombi 5 21 uhr`).\n"
            "• **`!kombi <Anzahl> <Wettbewerb>`** → Nur für diesen Wettbewerb (z. B. `!kombi 9 champions league`, `!kombi 5 bundesliga`).\n"
            "• **`!kombi <Anzahl> tore`** → Reine Tor-Kombi (z. B. `!kombi 5 tore`)."
        ),
        inline=False
    )
    embed.add_field(
        name="🔥 4. Sharp-Money & Value-Scanner",
        value="• **`!value`** → Vergleicht Profi-Buchmacher (Pinnacle) mit dem Markt und zeigt bevorstehende Value-Spots.",
        inline=False
    )
    embed.add_field(
        name="📖 5. Sporttip-Lexikon & System-Check",
        value=(
            "• **`!begriffe`** → Erklärt alle deutschen Sporttip-Märkte.\n"
            "• **`!status`** (oder `!limit`) → Prüft die Verbindung zu den Männer-Ligen und The Odds API.\n"
            "• **`!ping`** → Prüft, ob der Bot online ist."
        ),
        inline=False
    )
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
            "• **Endergebnis - Vorzeitige Auszahlung (2up):** Führt dein Team irgendwann mit **2 Toren Vorsprung**, gilt die Wette sofort als gewonnen."
        ),
        inline=False
    )
    embed.add_field(
        name="🛡️ Doppelte Chance & 2-Weg",
        value=(
            "• **Doppelte Chance (1X / X2 / 12):** 1X = Heimsieg oder Remis | X2 = Remis oder Auswärtssieg | 12 = Heim- oder Auswärtssieg.\n"
            "• **2-Weg (bei Unentschieden Einsatz zurück):** Bei Sieg gibt es Geld, bei Unentschieden Einsatz zurück (Quote 1.00)."
        ),
        inline=False
    )
    embed.add_field(
        name="⚽ Over/Under Tore & Erzielen beide Teams ein Tor?",
        value=(
            "• **Over/Under Tore (Over 1.5 / 2.5):** Over 1.5 = mindestens 2 Tore | Over 2.5 = mindestens 3 Tore.\n"
            "• **Erzielen beide Teams ein Tor? (Ja / Nein):** Ja = beide treffen mindestens 1x.\n"
            "• **Team 1 / Team 2 - Over/Under Tore:** Tore nur dieser einen Mannschaft."
        ),
        inline=False
    )
    embed.add_field(
        name="🔗 Sporttip Kombi-Märkte & Halbzeit-Wetten",
        value=(
            "• **1-X-2 und Over/Under 2.5 / Doppelte Chance und Over/Under 1.5:** Beide Bedingungen im selben Spiel.\n"
            "• **Gewinnt Team 1/2 mindestens eine Halbzeit?:** Dein Team gewinnt entweder die 1. oder die 2. Halbzeit."
        ),
        inline=False
    )
    embed.add_field(
        name="👟 Spieler-Märkte",
        value=(
            "• **Spieler erzielt ein Tor:** Der gewählte Spieler schiesst mindestens 1 Tor.\n"
            "• **Spieler Torvorlagen:** Der gewählte Spieler gibt mindestens 1 Torvorlage (Assist)."
        ),
        inline=False
    )
    await ctx.send(embed=embed)


@bot.command(name="limit", aliases=["status", "quota"])
async def status_check(ctx):
    status_msg = await ctx.send("⏳ Prüfe Verbindung zu den Männer-Ligen und The Odds API...")

    def check_sources():
        games_today = get_upcoming_matches_for_days([0])
        odds_status = "Nicht geprüft"
        if ODDS_API_KEY:
            try:
                r = HTTP_SESSION.get(
                    "https://api.the-odds-api.com/v4/sports",
                    params={"apiKey": ODDS_API_KEY},
                    timeout=6,
                )
                rem = r.headers.get("x-requests-remaining", "?")
                used = r.headers.get("x-requests-used", "?")
                odds_status = f"Aktiv (Verbraucht: **{used}**, Übrig: **{rem}**)"
            except Exception as e:
                odds_status = f"Fehler: {e}"
        return (
            f"✅ **Datenquellen-Status (Nur Männer-Profi-Ligen)**\n"
            f"• **Bevorstehende Männer-Spiele heute:** **{len(games_today)} Spiele** gefunden\n"
            f"• **Abgedeckte Ligen:** {len(ESPN_MENS_LEAGUES)} verifizierte Männer-Ligen + TheSportsDB + Odds API\n"
            f"• **The Odds API (Quoten):** {odds_status}"
        )

    msg = await asyncio.to_thread(check_sources)
    await status_msg.edit(content=msg)


@bot.command()
async def ping(ctx):
    await ctx.send("Pong! Sporttip-Profi-Kritiker-Bot (Nur Männer-Ligen) läuft. Schreib **`!hilfe`** für alle Befehle.")


@bot.command()
async def heute(ctx, *, filter_query: str = None):
    status_msg = await ctx.send("⏳ Lade heutige Männer-Spiele...")
    chunks = await asyncio.to_thread(fetch_today_matches, filter_query)
    if not chunks:
        msg = (
            f"Heute keine noch bevorstehenden Männer-Sporttip-Spiele gefunden für **{filter_query}**."
            if filter_query else
            "Heute stehen keine noch nicht begonnenen Männer-Spiele mehr an."
        )
        await status_msg.edit(content=msg)
        return

    total_pages = len(chunks)
    for idx, chunk in enumerate(chunks, start=1):
        title = (
            f"⚽ Bevorstehende Männer-Spiele heute ({filter_query})"
            if filter_query else
            "⚽ Bevorstehende Männer-Spiele heute (Sporttip Deutsch)"
        )
        if total_pages > 1:
            title += f" [{idx}/{total_pages}]"

        embed = discord.Embed(
            title=title,
            description=chunk,
            color=discord.Color.blue()
        )
        if idx == total_pages:
            embed.set_footer(text="Befehle: !analyse <Team> | !kombi 9 champions league | !status | !hilfe")

        if idx == 1:
            await status_msg.edit(content=None, embed=embed)
        else:
            await ctx.send(embed=embed)


@bot.command()
async def analyse(ctx, *, team: str = None):
    if not team:
        await ctx.send("Bitte gib ein Team an, z. B. `!analyse FC Barcelona`, `!analyse Bayern München` oder `!analyse FC Basel`.")
        return

    status_msg = await ctx.send(f"🔍 Suche Spiel- & Quoten-Daten für **{team}**...")
    data, error = await asyncio.to_thread(fetch_match_data, team)
    if error:
        await status_msg.edit(content=error)
        return

    await status_msg.edit(content=f"🧠 Erstelle Sporttip-Profi-Analyse für **{data['match']}**...")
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
    embed.set_footer(text="Sporttip (Swisslos) Deutsch • Nur Männer-Profi-Spiele • !begriffe für Infos")
    await status_msg.edit(content=None, embed=embed)


@bot.command()
async def kombi(ctx, *, query: str = None):
    anzahl, league_filter, goals_only, time_filter = parse_kombi_query(query)

    if anzahl < 2:
        await ctx.send("Eine Kombi braucht mindestens **2** Spiele, z. B. `!kombi 4 21 uhr` oder `!kombi 9 champions league`.")
        return

    status_msg = await ctx.send("🎟️ Sammle Spiele, Quoten & baue deine Sporttip-Kombi...")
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
            embed.set_footer(text="Nur Männer-Spiele • Gesamtquote ist ein Richtwert • Schreib !begriffe für Infos")

        if idx == 1:
            await status_msg.edit(content=None, embed=embed)
        else:
            await ctx.send(embed=embed)


@bot.command()
async def value(ctx):
    status_msg = await ctx.send("🔥 Scanne Quoten (Pinnacle vs. Markt) nach Value-Spots...")
    result = await asyncio.to_thread(scan_sharp_money)
    embed = discord.Embed(
        title="🔥 Sharp-Money & Value-Scanner (Pinnacle vs. Markt)",
        description=result[:3800],
        color=discord.Color.red()
    )
    embed.set_footer(text="Nur bevorstehende Männer-Spiele • Vergleicht Profi-Quoten (Pinnacle) mit dem Markt")
    await status_msg.edit(content=None, embed=embed)


def start_web_server():
    port = int(os.environ.get("PORT", 10000))
    app = create_app(sys.modules[__name__])
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="warning")


threading.Thread(target=start_web_server, daemon=True).start()

while True:
    try:
        if not DISCORD_TOKEN:
            print("FEHLER: DISCORD_TOKEN fehlt!")
            time.sleep(60)
            continue
        bot.run(DISCORD_TOKEN)
    except Exception as e:
        print(f"[Discord Neustart in 15s wegen Fehler]: {e}")
        time.sleep(15)
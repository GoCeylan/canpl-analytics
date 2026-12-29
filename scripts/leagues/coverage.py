"""Coverage ledger: every Canadian league we know of, what its official source publishes,
what we have collected, and the gap. This table is the source of truth for gaps.

`SOURCES` is maintained by hand from direct checks of each source (date in `checked`).
"Collected" is computed from data/leagues, so it can never drift from reality.

    venv/bin/python -m scripts.leagues.coverage        # writes coverage.csv (+ .xlsx if openpyxl)
"""
from __future__ import annotations

import csv
from pathlib import Path

from scripts.leagues.common import DATA, ROOT

CHECKED = "2026-12-20"

# Columns: key, level, competition, gender, age group, region, official source, platform,
# access, publishes (S=standings R=results P=player stats), seasons at source,
# data dirs (globs under data/leagues, or "cpl"), note on gap / next action.
SOURCES = [
    # ---- Professional ----
    ("cpl", "1 pro", "Canadian Premier League", "men", "senior", "National", "cplsoccer.com (official feed)", "SDP", "ok", "SRP", "2019–2026", "cpl", ""),
    ("nsl", "1 pro", "Northern Super League", "women", "senior", "National", "nsl.ca", "Craft CMS (server-rendered)", "ok", "SRP", "2025–2026", "nsl/*", "2025: results (via the schedule's Year selector) and standings computed from them. Player and club stats are served for the current season only, so 2025 player stats are not available."),
    ("mls-can", "1 pro (US league)", "MLS: Toronto FC, Vancouver Whitecaps, CF Montréal", "men", "senior", "National", "mlssoccer.com", "MLS", "ok (robots allows)", "SRP", "1996–", "", "Not collected: Canadian clubs in a US league. Decide if in scope."),
    ("mlsnp-can", "3 pro reserve", "MLS Next Pro: Whitecaps FC 2, Toronto FC II", "men", "senior / U23", "National", "mlsnextpro.com", "MLS", "ok (robots allows)", "SRP", "2022–", "", "Not collected. Decide if in scope."),
    ("can-champ", "cup", "Canadian Championship (TELUS Canadian Championship)", "men", "senior", "National", "canadasoccer.com", "Canada Soccer", "unchecked", "R", "2008–", "", "Not collected: results only; check source format."),
    # ---- Tier 3 (provincial premier leagues) ----
    ("opl1-m", "3", "Ontario Premier League 1", "men", "senior", "ON", "oplsoccer.ca", "WordPress + COMET (aca_ajax)", "ok", "SR", "2024–2026", "opl/mens_ontario_premier_league_1", "Backfill of 2024–2025 results in progress (day-by-day walk, stops early once the standings' game count is reached)."),
    ("opl1-w", "3", "Ontario Premier League 1", "women", "senior", "ON", "oplsoccer.ca", "WordPress + COMET (aca_ajax)", "ok", "SR", "2024–2026", "opl/womens_ontario_premier_league_1", "Backfill of 2024–2025 results in progress."),
    ("opl2-m", "4", "Ontario Premier League 2", "men", "senior", "ON", "oplsoccer.ca", "WordPress + COMET (aca_ajax)", "ok", "SR", "2024–2026", "opl/mens_ontario_premier_league_2", "Results backfill 2024–2026 in progress."),
    ("opl2-w", "4", "Ontario Premier League 2", "women", "senior", "ON", "oplsoccer.ca", "WordPress + COMET (aca_ajax)", "ok", "SR", "2024–2026", "opl/womens_ontario_premier_league_2", "Results backfill 2024–2026 in progress."),
    ("opl3-m", "5", "OPL 3 (Central, Northeast, Southwest)", "men", "senior", "ON", "oplsoccer.ca", "WordPress + COMET (aca_ajax)", "ok", "SR", "2024–2026", "opl/mens_opl_3_*", "Results backfill 2024–2026 in progress."),
    ("opl3-w", "5", "OPL 3 (Central, Northeast, Southwest)", "women", "senior", "ON", "oplsoccer.ca", "WordPress + COMET (aca_ajax)", "ok", "SR", "2024–2026", "opl/womens_opl_3_*", "Results backfill 2024–2026 in progress."),
    ("opl-u20-m", "youth", "OPL U-20 (incl. Fall U-20)", "men", "U20", "ON", "oplsoccer.ca", "WordPress + COMET (aca_ajax)", "ok", "SR", "2024–2026", "opl/mens_opl*u_20*", "Results backfill 2024–2026 in progress. Team-level only (minors)."),
    ("opl-u20-w", "youth", "OPL U-20 (incl. 2024 U-20 Reserves)", "women", "U20", "ON", "oplsoccer.ca", "WordPress + COMET (aca_ajax)", "ok", "SR", "2024–2026", "opl/womens_opl_u_20_*;opl/league1_u_20_reserves_womens", "Results backfill 2024–2026 in progress. Team-level only (minors)."),
    ("opl-cups", "cup", "OPL Cup, Pro/Rel playoffs, OPL 3 & U-20 playoffs", "both", "senior / U20", "ON", "oplsoccer.ca", "WordPress + COMET (aca_ajax)", "ok", "R", "2024–2026", "", "Brackets: no standings; results need the day walk."),
    ("bcpl-m", "3", "BC Premier League", "men", "senior", "BC", "bcplsoccer.ca", "WordPress + COMET (aca_ajax)", "ok", "SR", "2024–2026", "bcpl/mens_british_columbia_premier_league", "Backfill of 2024–2025 results in progress."),
    ("bcpl-w", "3", "BC Premier League", "women", "senior", "BC", "bcplsoccer.ca", "WordPress + COMET (aca_ajax)", "ok", "SR", "2024–2026", "bcpl/womens_british_columbia_premier_league", "Backfill of 2024–2025 results in progress."),
    ("apl-m", "3", "Alberta Premier League", "men", "senior", "AB", "aplsoccer.ca", "WordPress + COMET (aca_ajax)", "ok", "SR", "2024–2026", "apl/mens_alberta_premier_league", "Backfill of 2024–2025 results in progress."),
    ("apl-w", "3", "Alberta Premier League", "women", "senior", "AB", "aplsoccer.ca", "WordPress + COMET (aca_ajax)", "ok", "SR", "2024–2026", "apl/womens_alberta_premier_league", "Backfill of 2024–2025 results in progress."),
    ("lspro", "3", "LS Pro / Ligue2 Québec (ex-PLSQ)", "both", "senior", "QC", "ligue1quebec.ca → page.spordle.com; lsproqc.com", "Spordle", "blocked", "SRP", "2012–", "", "lsproqc.com: robots.txt names ClaudeBot, 403 to automated requests. Spordle page refuses non-browser clients. Not collected."),
    ("ppl-sk", "3", "Prairies Premier League", "both", "senior", "SK", "sasksoccer.com", "RAMP InterActive (Blazor)", "ok", "SRP", "see seasons_collected", "ramp/sask", "Collected via the official CSV export (results; standings computed from results)."),
    # ---- Adult amateur ----
    ("mmsl", "amateur", "Manitoba Major Soccer League", "both", "senior", "MB", "mmsl.ca", "RAMP InterActive (Blazor)", "ok", "SRP", "see seasons_collected", "ramp/mmsl", "Collected via the official CSV export. Standings computed from results."),
    ("psl-sk", "amateur", "Prairie Soccer League", "both", "senior", "SK", "sasksoccer.com", "RAMP InterActive (Blazor)", "ok", "SR", "see seasons_collected", "ramp/sask", "RAMP collector needed."),
    ("vmsl", "amateur", "Vancouver Metro Soccer League", "men", "senior", "BC", "vmslsoccer.com", "JS app", "robots-disallowed", "SR", "unknown", "", "Standings, schedule and stats are served from /webapps/ (SportsPlus), which robots.txt disallows for all crawlers. Not collected."),
    ("mwsl", "amateur", "Metro Women's Soccer League", "women", "senior", "BC", "mwsl.com", "SportsPlus (spappz)", "robots-disallowed", "SR", "unknown", "", "Standings, schedule and stats are served from /webapps/ (SportsPlus), which robots.txt disallows for all crawlers. Not collected."),
    ("pcsl", "amateur", "Pacific Coast Soccer League", "both", "senior", "BC", "pcslsoccer.com", "?", "unreachable", "SR", "unknown", "", "Site did not respond (2026-12-20)."),
    ("amsl", "amateur", "Alberta Major Soccer League", "both", "senior", "AB", "?", "?", "not found", "SR", "unknown", "", "No official site found."),
    # ---- University ----
    ("oua-m", "university", "U SPORTS: OUA", "men", "university", "ON", "oua.ca", "PrestoSports", "ok (10 s crawl delay)", "SRP", "≥2019-20", "usports/oua_men", "Seasons before 2024-25 not collected."),
    ("oua-w", "university", "U SPORTS: OUA", "women", "university", "ON", "oua.ca", "PrestoSports", "ok (10 s crawl delay)", "SRP", "≥2019-20", "usports/oua_women", "Seasons before 2024-25 not collected."),
    ("cw-m", "university", "U SPORTS: Canada West", "men", "university", "West", "canadawest.org", "PrestoSports", "ok (10 s crawl delay)", "SRP", "≥2019-20", "usports/canadawest_men", "Seasons before 2024-25 not collected."),
    ("cw-w", "university", "U SPORTS: Canada West", "women", "university", "West", "canadawest.org", "PrestoSports", "ok (10 s crawl delay)", "SRP", "≥2019-20", "usports/canadawest_women", "Seasons before 2024-25 not collected."),
    ("aus-m", "university", "U SPORTS: AUS", "men", "university", "Atlantic", "atlanticuniversitysport.com", "PrestoSports", "ok (10 s crawl delay)", "SRP", "≥2019-20", "usports/aus_men", "Seasons before 2024-25 not collected."),
    ("aus-w", "university", "U SPORTS: AUS", "women", "university", "Atlantic", "atlanticuniversitysport.com", "PrestoSports", "ok (10 s crawl delay)", "SRP", "≥2019-20", "usports/aus_women", "Seasons before 2024-25 not collected."),
    ("rseq-u", "university", "U SPORTS: RSEQ (outdoor)", "both", "university", "QC", "rseq-stats.ca → diffusion.rseq.ca", "S1 (JS-rendered)", "ok", "SR", "current + archive page", "rseq/university_men;rseq/university_women", "Past seasons are on rseq-stats.ca/ligues_archivees: not collected."),
    ("rseq-u-int", "university", "RSEQ university indoor", "both", "university", "QC", "rseq-stats.ca", "S1 (JS-rendered)", "ok", "SR", "current", "rseq/university_indoor_*", "Indoor season not started at check time (empty)."),
    ("usports-nat", "university", "U SPORTS national championships", "both", "university", "National", "en.usports.ca", "PrestoSports", "ok (10 s crawl delay)", "R", "unknown", "", "Not collected."),
    # ---- College ----
    ("rseq-c-d1", "college", "RSEQ College D1 (CEGEP)", "both", "college (17–19)", "QC", "rseq-stats.ca", "S1 (JS-rendered)", "ok", "SR", "current + archive page", "rseq/college_d1_*", "Team-level only (minors)."),
    ("rseq-c-d2d3", "college", "RSEQ College D2/D3 (Nord-Est, Sud-Ouest)", "both", "college (17–19)", "QC", "rseq-stats.ca", "S1 (JS-rendered)", "ok", "SR", "current", "rseq/college_ne_*;rseq/college_so_*", "Collected: D2, D3, indoor and futsal in both regions (auto-discovered from the RSEQ menu). Team-level only (minors)."),
    ("ccaa-nat", "college", "CCAA national championships", "both", "college", "National", "ccaa.ca", "PrestoSports", "rate-limited", "R", "≥2025-26", "", "Not collected."),
    ("pacwest", "college", "PACWEST (BC colleges)", "both", "college", "BC", "pacwestbc.ca", "PrestoSports", "ok", "SRP", "≥2024-25", "usports/pacwest_*", "Not collected: usports.py parser should work as is."),
    ("acac", "college", "ACAC (Alberta colleges)", "both", "college", "AB", "acac.ab.ca", "PrestoSports", "ok", "SRP", "≥2024-25", "usports/acac_*", "Not collected: usports.py parser should work as is."),
    ("ocaa", "college", "OCAA (Ontario colleges)", "both", "college", "ON", "ocaa.com", "PrestoSports", "ok", "SRP", "≥2024-25", "usports/ocaa_*", "Not collected: usports.py parser should work as is."),
    ("acaa", "college", "ACAA (Atlantic colleges)", "both", "college", "Atlantic", "acaa.ca", "PrestoSports", "ok", "SRP", "≥2024-25", "usports/acaa_*", "Not collected: usports.py parser should work as is."),
    # ---- Youth player-development leagues (minors: team-level only) ----
    ("apdl", "youth", "Alberta Player Development League (U13–U17)", "both", "U13–U17", "AB", "apdl.albertasoccer.com", "RAMP InterActive (Blazor)", "ok", "SR", "see seasons_collected", "ramp/apdl", "Collected via the official CSV export (seasons back to 2022): U14–U17 divisions. Team-level only (minors). Standings computed from results. Gap: no U13 games in the export; served as one competition (not split per age)."),
    ("sk-excel", "youth", "Saskatchewan youth leagues (EXCEL etc.)", "both", "U9–U19", "SK", "sasksoccer.com", "RAMP InterActive (Blazor)", "ok", "SR", "see seasons_collected", "ramp/sask", "Collected via the official CSV export: U9–U19 divisions (incl. U11/U12). Team-level only (minors). Gap: served as one competition, age group per division (not yet split per age)."),
    ("bcspl", "youth", "BC Soccer Premier League (U14–U18)", "both", "U14–U18", "BC", "BC Soccer app", "app only", "app only", "SR", "—", "", "Standings and results are published only in the BC Soccer mobile app."),
    ("opdl", "youth", "Ontario Player Development League", "both", "U13–U17", "ON", "ontariosoccer.net", "?", "blocks AI agents", "SR", "—", "", "ontariosoccer.net robots.txt blocks AI agents by name."),
    ("plsjq", "youth", "Première ligue de soccer juvénile du Québec", "both", "U14–U17", "QC", "soccerquebec.org (Juvénile)", "blocks AI agents", "unchecked", "SR", "—", "", "soccerquebec.org robots.txt blocks ClaudeBot and anthropic-ai entirely. Not collected."),
    ("u12-under", "youth", "U12 and younger (all provinces)", "both", "U4–U12", "All", "—", "—", "not published", "—", "—", "", "Canada Soccer's youth development guidelines: no scores or standings kept at these ages, so mostly nothing is published. Exception: Saskatchewan's U9–U12 results (see sk-excel)."),
    ("grassroots", "youth", "Club and district youth leagues", "both", "U4–U18", "All", "GotSport, Spordle, TeamSnap, club sites", "various", "mostly login", "R", "—", "", "Hundreds of sources, mostly behind logins. Out of scope."),
]

HEADER = ["key", "level", "competition", "gender", "age_group", "region", "official_source", "platform", "access",
          "publishes", "seasons_at_source", "seasons_collected", "missing_in_collected_seasons", "status", "gap_and_next_action",
          "checked"]


def collected(dirs: str) -> dict[str, set[str]]:
    """season -> datasets present on disk."""
    if dirs == "cpl":
        return {str(y): {"standings", "matches", "player_stats"} for y in range(2019, 2027)}
    out: dict[str, set[str]] = {}
    for pattern in filter(None, dirs.split(";")):
        for d in DATA.glob(pattern):
            for f in d.rglob("*.csv"):
                out.setdefault(f.parent.name, set()).add(f.stem)
    return dict(sorted(out.items()))


WANT = {"S": "standings", "R": "matches", "P": "player_stats"}


def status(publishes: str, by_season: dict[str, set[str]]) -> tuple[str, str]:
    if not by_season:
        return "not collected", ""
    want = [WANT[c] for c in publishes if c in WANT]
    holes = [f"{season}: no {', '.join(w for w in want if w not in sets)}"
             for season, sets in by_season.items() if any(w not in sets for w in want)]
    return ("complete for collected seasons" if not holes else "partial"), "; ".join(holes)


def main() -> None:
    rows = []
    for (key, level, comp, gender, age, region, src, platform, access, pub, at_src, dirs, note) in SOURCES:
        by_season = collected(dirs)
        st, holes = status(pub, by_season)
        rows.append([key, level, comp, gender, age, region, src, platform, access, pub, at_src,
                     ", ".join(by_season), holes, st, note, CHECKED])
    out = DATA / "coverage.csv"
    with out.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(HEADER)
        w.writerows(rows)
    print(f"wrote {out.relative_to(ROOT)} ({len(rows)} competitions)")
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
        from openpyxl.utils import get_column_letter
    except ImportError:
        return
    wb = Workbook()
    ws = wb.active
    ws.title = "Coverage"
    ws.append(HEADER)
    for r in rows:
        ws.append(r)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F2937")
    fills = {"complete": "DCFCE7", "partial": "FEF9C3", "not collected": "FEE2E2"}
    for row in ws.iter_rows(min_row=2):
        st = row[HEADER.index("status")].value
        color = next((v for k, v in fills.items() if st.startswith(k)), None)
        if color:
            row[HEADER.index("status")].fill = PatternFill("solid", fgColor=color)
    widths = {"competition": 44, "official_source": 34, "gap_and_next_action": 80, "seasons_collected": 30, "missing_in_collected_seasons": 50}
    for i, h in enumerate(HEADER, 1):
        ws.column_dimensions[get_column_letter(i)].width = widths.get(h, 16)
    ws.freeze_panes = "C2"
    ws.auto_filter.ref = ws.dimensions
    xlsx = out.with_suffix(".xlsx")
    wb.save(xlsx)
    print(f"wrote {xlsx.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

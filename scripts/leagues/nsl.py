"""Northern Super League (women's pro, tier 1) — official stats from nsl.ca.

Collects the current season's player stats (every page), club stats and standings
from the league's own server-rendered pages.

    venv/bin/python -m scripts.leagues.nsl [--season 2026]
"""
from __future__ import annotations

import argparse
import re
from datetime import date

from scripts.leagues.common import DATA, fetch, num, table_rows, text, write_csv

BASE = "https://www.nsl.ca"

PLAYER_COLS = [
    ("GP", "games"), ("STA", "starts"), ("TPL", "minutes"), ("G", "goals"), ("SV", "saves"),
    ("PA", "pass_accuracy_pct"), ("GA", "assists"), ("TS", "shots"), ("SOT", "shots_on_target"),
    ("TCH", "touches"), ("TT", "tackles"), ("OFS", "offsides"), ("TFW", "fouls_won"),
    ("TFC", "fouls_conceded"), ("YC", "yellow_cards"), ("TRC", "red_cards"),
]


def _player_rows(page: str) -> list[dict]:
    out = []
    for tr in re.findall(r"<tr\b[^>]*>(.*?)</tr>", page, flags=re.S):
        tds = re.findall(r"<td\b[^>]*>(.*?)</td>", tr, flags=re.S)
        if len(tds) < 3 + len(PLAYER_COLS):
            continue
        name_m = re.search(r'<span class="hidden md:block">\s*(.*?)\s*</span>', tds[1], flags=re.S)
        url_m = re.search(r'href="([^"]+)"', tds[1])
        club_url = re.search(r'href="([^"]+)"', tds[2])
        row = {
            "player": text(name_m.group(1)) if name_m else text(tds[1]),
            "club": text(tds[2]),
            "club_url": club_url.group(1) if club_url else "",
            "player_url": url_m.group(1) if url_m else "",
        }
        for (_, key), cell in zip(PLAYER_COLS, tds[3:]):
            row[key] = num(text(cell))
        out.append(row)
    return out


def players() -> list[dict]:
    seen, rows, page_no = set(), [], 1
    while page_no <= 50:
        page = fetch(f"{BASE}/stats?tab=player-stats&currentPage={page_no}")
        new = [r for r in _player_rows(page) if (r["player"], r["club"]) not in seen]
        if not new:
            break
        for r in new:
            seen.add((r["player"], r["club"]))
        rows += new
        page_no += 1
    return rows


LABELS = {
    "Points": "points", "Matches Played": "played", "Matches Won": "wins", "Matches Lost": "losses",
    "Matches Drawn": "draws", "Goals For": "goals_for", "Goals Against": "goals_against",
    "Goal Difference": "goal_diff", "Goals": "goals", "Assists": "assists", "Penalties Taken": "penalties_taken",
    "Penalties Conceded": "penalties_conceded", "Total Fouls Conceded": "fouls_conceded",
    "Total Fouls Won": "fouls_won", "Offsides": "offsides", "Yellow Cards": "yellow_cards",
}


def _table(url: str) -> tuple[list[str], list[list]]:
    """Header cells look like 'MP Matches Played'; the club cell like 'OTT Ottawa Rapid FC'."""
    rows = [r for r in table_rows(fetch(url)) if r]
    if not rows:
        return [], []
    header = []
    for i, h in enumerate(rows[0]):
        code, _, label = h.partition(" ")
        key = "position" if i == 0 else "club_code" if code == "Clubs" else LABELS.get(label)
        if key is None:
            raise ValueError(f"unknown NSL column {h!r}: add it to LABELS")
        header.append(key)
    if "club_code" in header:
        header.insert(header.index("club_code") + 1, "club")
    body = []
    for r in rows[1:]:
        r = list(r)
        if "club_code" in header:
            i = header.index("club_code")
            code, _, name = r[i].partition(" ")
            r[i:i + 1] = [code, name]
        body.append([num(v) for v in r])
    return header, body


def club_stats() -> tuple[list[str], list[list]]:
    return _table(f"{BASE}/stats?tab=club-stats")


def standings() -> tuple[list[str], list[list]]:
    return _table(f"{BASE}/standings")


CLUBS = {"vancouver": "Vancouver Rise FC", "toronto": "AFC Toronto", "montreal": "Montreal Roses FC",
         "ottawa": "Ottawa Rapid FC", "calgary": "Calgary Wild FC", "halifax": "Halifax Tides FC"}


SEASON_IDS = {2025: "180470"}  # past seasons: id from the schedule page's Year selector


def schedule_html(season: int) -> str:
    """Current season: the schedule page. Past seasons: the same component request the page's
    Year selector sends (the site's own public endpoint)."""
    page = fetch(f"{BASE}/schedule")
    if season not in SEASON_IDS:
        return page
    import html as _html
    import json as _json
    from urllib.parse import urlencode
    cfg = next(_json.loads(_html.unescape(v))["sprig:config"] for v in re.findall(r'data-hx-vals="([^"]+)"', page)
               if "_reactive-schedule" in _html.unescape(v))
    return fetch(f"{BASE}/index.php?" + urlencode({"p": "actions/sprig-core/components/render",
                                                   "sprig:config": cfg, "seasonId": SEASON_IDS[season]}))


def matches(season: int) -> list[list]:
    """One row per game card: '<phase> [venue] <home city> <h> <a> <away city> <status>'.
    Game URLs carry the date (date-home-away in 2026, home-away-date in 2025)."""
    page = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", schedule_html(season), flags=re.S)
    page = re.sub(r'href="(?:https://www\.nsl\.ca)?/games/([a-z-]*?)-?(\d{4}-\d{2}-\d{2})-?([a-z-]*)\s*"',
                  lambda m: f'href="GAME:{m.group(2)}-{m.group(1) or m.group(3)}"', page)
    parts = re.split(r'href="GAME:(\d{4}-\d{2}-\d{2})-([a-z-]+)"', page)
    cities = "|".join(c.title() for c in CLUBS)
    card = re.compile(rf"^>?\s*(Regular Season|Playoffs)\s+(.*?)\s*\b({cities})\s+(\d+)\s+(\d+)\s+({cities})\s+(\w+)")
    upcoming = re.compile(rf"^>?\s*(Regular Season|Playoffs)\s+(.*?)\s*\b({cities})\s+(?:vs\.?\s+)?({cities})\b")
    out, seen = [], set()
    for k in range(1, len(parts) - 2, 3):
        day, slug, seg = parts[k], parts[k + 1], text(parts[k + 2])[:300]
        if (day, slug) in seen:
            continue
        seen.add((day, slug))
        m = card.match(seg)
        if m:
            phase, venue, hc, hg, ag, ac, status = m.groups()
            out.append([day, CLUBS[hc.lower()], CLUBS[ac.lower()], int(hg), int(ag), status, phase, venue or None])
            continue
        u = upcoming.match(seg)
        if u:
            out.append([day, CLUBS[u.group(3).lower()], CLUBS[u.group(4).lower()], None, None, "Scheduled", u.group(1), u.group(2) or None])
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", type=int, default=date.today().year)
    ap.add_argument("--past", action="store_true", help="also collect past seasons' results (SEASON_IDS)")
    a = ap.parse_args()
    season = a.season
    if a.past:
        for past in SEASON_IDS:
            ms = matches(past)
            if ms:
                print(f"NSL {past} (results)")
                write_csv(DATA / "nsl" / str(past) / "matches.csv",
                          ["season", "date", "home", "away", "home_goals", "away_goals", "status", "phase", "venue"],
                          [[past, *m] for m in sorted(ms)])
                from scripts.leagues.ramp import table
                games = [{"division": "", "home": m[1], "away": m[2], "home_goals": m[3], "away_goals": m[4]}
                         for m in ms if m[6] == "Regular Season"]
                write_csv(DATA / "nsl" / str(past) / "standings.csv",
                          ["season", "position", "club", "played", "wins", "draws", "losses", "goals_for", "goals_against",
                           "goal_diff", "points", "source"],
                          [[past, *r[1:], "computed from official results"] for r in table(games)])
    out = DATA / "nsl" / str(season)
    print(f"NSL {season}")

    ps = players()
    keys = ["player", "club", *[k for _, k in PLAYER_COLS], "player_url", "club_url"]
    write_csv(out / "player_stats.csv", ["season", *keys], [[season, *[p[k] for k in keys]] for p in ps])

    h, rows = club_stats()
    if rows:
        write_csv(out / "club_stats.csv", ["season", *h], [[season, *r] for r in rows])

    ms = matches(season)
    if ms:
        write_csv(out / "matches.csv", ["season", "date", "home", "away", "home_goals", "away_goals", "status", "phase", "venue"],
                  [[season, *m] for m in sorted(ms)])

    h, rows = standings()
    if rows:
        write_csv(out / "standings.csv", ["season", *h], [[season, *r] for r in rows])


if __name__ == "__main__":
    main()

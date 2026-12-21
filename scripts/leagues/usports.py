"""U SPORTS university soccer (men's and women's), from the conferences' official stats sites.

    oua         Ontario University Athletics       oua.ca
    canadawest  Canada West                        canadawest.org
    aus         Atlantic University Sport          atlanticuniversitysport.com

(RSEQ, Quebec, publishes on rseq-stats.com: not covered yet.)
All three run the same stats platform, so one parser covers them. robots.txt sets a
10 s crawl delay, which common.fetch obeys.

    venv/bin/python -m scripts.leagues.usports --seasons 2026-27 2025-26
"""
from __future__ import annotations

import argparse
import re
from datetime import datetime

from scripts.leagues.common import DATA, fetch, num, table_rows, text, write_csv

CONFS = {
    "oua": ("Ontario University Athletics", "ON", "https://www.oua.ca"),
    "canadawest": ("Canada West", "West", "https://www.canadawest.org"),
    "aus": ("Atlantic University Sport", "Atlantic", "https://www.atlanticuniversitysport.com"),
    # CCAA college conferences: same platform, same parser.
    "pacwest": ("PACWEST", "BC", "https://www.pacwestbc.ca"),
    "acac": ("Alberta Colleges Athletic Conference", "AB", "https://acac.ab.ca"),
    "ocaa": ("Ontario Colleges Athletic Association", "ON", "https://www.ocaa.com"),
    "acaa": ("Atlantic Collegiate Athletic Association", "Atlantic", "https://www.acaa.ca"),
}
COLLEGE = {"pacwest", "acac", "ocaa", "acaa"}
SPORTS = {"msoc": "men", "wsoc": "women"}

FIELD_TABLES = ("stats-bio-subs-sc-0", "stats-bio-subs-sh-0", "stats-bio-subs-ms-0")
KEEPER_TABLES = ("stats-bio-subs-g-0", "stats-bio-subs-gext-0")


def _tables_by_id(page: str) -> dict[str, list[list[str]]]:
    out = {}
    for m in re.finditer(r"<table\b.*?</table>", page, flags=re.S):
        ids = re.findall(r'id="(stats-bio-subs-[a-z]+-\d+)"', page[max(0, m.start() - 3000):m.start()])
        if ids:
            out[ids[-1]] = [r for r in table_rows(m.group(0)) if r]
    return out


def _merge(tables: list[list[list[str]]]) -> tuple[list[str], list[list]]:
    """Join a player's rows from several tables on (Name, Team)."""
    header: list[str] = ["player", "team"]
    players: dict[tuple, dict] = {}
    for rows in tables:
        if not rows:
            continue
        cols = [c.lower() for c in rows[0]]
        ni, ti = cols.index("name"), cols.index("team")
        for c in cols:
            if c not in ("rk", "name", "team") and c not in header:
                header.append(c)
        for r in rows[1:]:
            key = (r[ni], r[ti])
            p = players.setdefault(key, {"player": r[ni], "team": r[ti]})
            for c, v in zip(cols, r):
                if c not in ("rk", "name", "team"):
                    p[c] = num(v)
    return header, [[p.get(h) for h in header] for p in players.values()]


def _team(name: str) -> str:
    """'TKU (-x) , tournament seed -x' -> 'TKU'."""
    return re.split(r"\s*\(|\s*,\s*tournament seed", name)[0].strip()


def standings(base: str, sport: str, season: str) -> list[list]:
    page = fetch(f"{base}/sports/{sport}/{season}/standings")
    rows = []
    for m in re.finditer(r"<table\b.*?</table>", page, flags=re.S):
        heads = re.findall(r"<h3[^>]*>(.*?)</h3>", page[max(0, m.start() - 4000):m.start()], flags=re.S)
        division = text(heads[-1]) if heads else ""
        t = [r for r in table_rows(m.group(0)) if r]
        hi = next((i for i, r in enumerate(t) if r[:2] == ["Team", "GP"]), None)
        if hi is None:
            continue
        head = t[hi]
        rec = next((i for i, h in enumerate(head) if h in ("W-L-T", "Record")), 2)
        pts = next((i for i, h in enumerate(head) if h.upper() in ("PTS", "POINTS")), None)
        gf = next((i for i, h in enumerate(head) if h in ("For", "GF")), None)
        ga = next((i for i, h in enumerate(head) if h in ("Aga.", "Against", "GA")), None)
        cols = {h: i for i, h in enumerate(head)}
        split = all(k in cols for k in ("W", "L")) and not any(h in cols for h in ("W-L-T", "Record"))
        for pos, r in enumerate(t[hi + 1:], 1):
            if split:
                if len(r) < len(head) or not r[cols["W"]].isdigit():
                    continue
                w, l, d = r[cols["W"]], r[cols["L"]], r[cols["D"]] if "D" in cols else (r[cols["T"]] if "T" in cols else "0")
            elif len(r) <= rec or not re.fullmatch(r"\d+(-\d+){1,2}", r[rec]):
                continue
            else:
                w, l, d = (r[rec].split("-") + ["0", "0"])[:3]
            rows.append([division, pos, _team(r[0]), num(r[1]), num(w), num(d), num(l),
                         num(r[pts]) if pts is not None and pts < len(r) else 3 * int(w) + int(d),
                         num(r[gf]) if gf is not None and gf < len(r) else None,
                         num(r[ga]) if ga is not None and ga < len(r) else None])
    return rows


def matches(base: str, sport: str, season: str) -> list[list]:
    page = fetch(f"{base}/sports/{sport}/{season}/schedule")
    out = []
    for card in re.split(r'<div class="card w-100 event-row', page)[1:]:
        classes = card.split('"', 1)[0]
        teams = [text(t) for t in re.findall(r'<span class="team-name">(.*?)</span>', card, flags=re.S)]
        scores = re.findall(r'<div class="flex-shrink-1">\s*(?:<span[^>]*></span>)?\s*(\d+)\s*</div>', card)
        date = re.search(r"(\d{2}/\d{2}/\d{4})", card)
        if not date:
            long_ = re.search(r'schedule, ([A-Z][a-z]+) (\d{1,2})"', card)
            short = long_ or re.search(r"<span>\s*[A-Z][a-z]+day, ([A-Z][a-z]{2}) (\d{1,2})\s*</span>", card)
            if short:
                first = int(season[:4])
                d = datetime.strptime(f"{short.group(1)[:3]} {short.group(2)} {first}", "%b %d %Y")
                if d.month < 7:
                    d = d.replace(year=first + 1)
                date = re.match(r"(.*)", d.strftime("%m/%d/%Y"))
        status = re.search(r'<div class="status">.*?<span>\s*([^<]+?)\s*</span>', card, flags=re.S)
        if len(teams) < 2 or not date:
            continue
        away, home = teams[0], teams[1]
        kind = "conference" if "conf" in classes.split() else "exhibition" if "Exhibition" in card else "non-conference"
        out.append([
            datetime.strptime(date.group(1), "%m/%d/%Y").date().isoformat(), home, away,
            num(scores[1]) if len(scores) == 2 else None, num(scores[0]) if len(scores) == 2 else None,
            status.group(1) if status else "", kind,
        ])
    return out


def matches_table(page: str, season: str) -> list[list]:
    """Table layout (Canada West, AUS): one <tr class="event-row"> per game, date in the aria-label."""
    first = int(season[:4])
    out = []
    for row in re.findall(r'<tr class="event-row([^"]*)"[^>]*>(.*?)</tr>', page, flags=re.S):
        classes, tr = row
        teams = [text(t) for t in re.findall(r'<span class="team-name">(.*?)</span>', tr, flags=re.S)]
        scores = [text(x) for x in re.findall(r'<span class="result[^"]*">\s*(?:<span[^>]*>\s*</span>)?\s*(\d+)', tr)]
        when = re.search(r'schedule, ([A-Z][a-z]+ \d{1,2})"', tr)
        if len(teams) < 2 or not when:
            continue
        d = datetime.strptime(f"{when.group(1)} {first}", "%B %d %Y")
        if d.month < 7:
            d = d.replace(year=first + 1)
        status = text(re.findall(r"<td[^>]*>(.*?)</td>", tr, flags=re.S)[3]).split("*")[0].split("#")[0].strip() if tr.count("<td") >= 4 else ""
        kind = "conference" if "conf" in classes.split() else "exhibition" if "Exhibition" in tr else "non-conference"
        ok = len(scores) == 2 and all(x.isdigit() for x in scores)
        out.append([d.date().isoformat(), teams[1], teams[0],
                    num(scores[1]) if ok else None, num(scores[0]) if ok else None, status, kind])
    return out


def run(conf: str, seasons: list[str]) -> None:
    name, region, base = CONFS[conf]
    for sport, gender in SPORTS.items():
        for season in seasons:
            out = DATA / "usports" / f"{conf}_{gender}" / season
            print(f"{name} {gender} {season}")
            st = standings(base, sport, season)
            if st:
                write_csv(out / "standings.csv",
                          ["season", "group", "position", "team", "played", "wins", "draws", "losses", "points",
                           "goals_for", "goals_against"],
                          [[season, *r] for r in st])
            ms = matches(base, sport, season) or matches_table(fetch(f"{base}/sports/{sport}/{season}/schedule"), season)
            if ms:
                write_csv(out / "matches.csv",
                          ["season", "date", "home", "away", "home_goals", "away_goals", "status", "kind"],
                          [[season, *r] for r in ms])
            tabs = _tables_by_id(fetch(f"{base}/sports/{sport}/{season}/players"))
            h, rows = _merge([tabs.get(t, []) for t in FIELD_TABLES])
            if rows:
                write_csv(out / "player_stats.csv", ["season", *h], [[season, *r] for r in rows])
            h, rows = _merge([tabs.get(t, []) for t in KEEPER_TABLES])
            if rows:
                write_csv(out / "goalkeeper_stats.csv", ["season", *h], [[season, *r] for r in rows])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--conf", choices=[*CONFS, "all", "college"], default="all")
    ap.add_argument("--seasons", nargs="+", default=["2026-27"])
    a = ap.parse_args()
    for conf in [c for c in CONFS if c not in COLLEGE] if a.conf == "all" else COLLEGE if a.conf == "college" else [a.conf]:
        for season in a.seasons:
            try:
                run(conf, [season])
            except Exception as e:  # a season the conference never published (404) must not stop the rest
                print(f"{conf} {season}: skipped ({str(e)[:80]})")


if __name__ == "__main__":
    main()

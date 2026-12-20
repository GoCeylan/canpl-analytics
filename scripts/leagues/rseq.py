"""RSEQ (Quebec student sport): university and college (CEGEP D1) soccer, men's and women's.

Source: rseq-stats.ca, whose league pages embed RSEQ's own results platform
(diffusion.rseq.ca); that page fills its tables with JavaScript, so it is rendered.
Team-level only for college (CEGEP squads include 17-year-olds): standings and results.

    venv/bin/python -m scripts.leagues.rseq
"""
from __future__ import annotations

import re

from scripts.leagues.common import DATA, fetch, num, render, table_rows, write_csv

BASE = "https://www.rseq-stats.ca"
PAGES = {
    "university_men": "universitaire/soccer-m",
    "university_women": "universitaire/soccer-f",
    "university_indoor_men": "universitaire/soccer-m-int",
    "university_indoor_women": "universitaire/soccer-f-int",
    "college_d1_men": "collegial/soccer-m-d1",
    "college_d1_women": "collegial/soccer-f-d1",
}


def parse(dom: str) -> tuple[str | None, list[list], list[list]]:
    rows = [r for r in table_rows(dom) if any(r)]
    season = None
    standings, matches = [], []
    header = None
    in_regular = False
    for r in rows:
        title = r[0] if r else ""
        m = re.search(r"\((\d{4}-\d{4})\)", title)
        if m:
            season = m.group(1)
            in_regular = "Classement de la saison régulière" in title or "Calendrier" in title
            header = None
            continue
        if r[:2] == ["Pos", "Équipe"]:
            header = r if header is None and not standings else header
            continue
        if header and in_regular and len(r) == len(header) and r[0].isdigit() and not standings_done(standings, r):
            standings.append(dict(zip(header, r)))
            continue
        if len(r) >= 9 and re.fullmatch(r"\d{4}-\d{2}-\d{2}", r[4] or ""):
            score = re.fullmatch(r"(\d+)\s*-\s*(\d+)", r[7].strip())
            matches.append([r[4], r[5], r[8], r[6], num(score.group(2)) if score else None,
                            num(score.group(1)) if score else None, r[11] if len(r) > 11 else ""])
    return season, standings, matches


def standings_done(standings: list[dict], r: list[str]) -> bool:
    """Only the first standings table (the overall one); later tables repeat teams."""
    return any(s["Équipe"] == r[1] for s in standings)


COLS = {"Pos": "position", "Équipe": "team", "MJ": "played", "V": "wins", "N": "draws", "D": "losses",
        "Forf": "forfeits", "BP": "goals_for", "BC": "goals_against", "PTS": "points"}


def discover() -> dict[str, str]:
    """PAGES plus every regional college soccer/futsal page in the site's league menu."""
    menu = fetch(f"{BASE}/{PAGES['university_men']}")
    found = dict(PAGES)
    for url in sorted(set(re.findall(r'value="https://www\.rseq-stats\.ca/(collegial/(?:ne|so)/(?:soccer|futsal)[^"]*)"', menu))):
        region, comp = url.split("/")[1], url.split("/")[2]
        gender = "women" if "-f" in comp else "men"
        level = re.search(r"d\d", comp)
        kind = "indoor" if "int" in comp else "futsal" if "futsal" in comp else level.group(0) if level else "league"
        found[f"college_{region}_{kind}_{gender}"] = url
    return found


def main() -> None:
    for key, path in discover().items():
        page = fetch(f"{BASE}/{path}")
        m = re.search(r'src="(https://diffusion\.rseq\.ca/[^"]+)"', page)
        if not m:
            print(f"{key}: no league embedded")
            continue
        url = m.group(1).replace("&amp;", "&")
        season, st, ms = parse(render(url))
        if not season:
            print(f"{key}: no season found")
            continue
        out = DATA / "rseq" / key / season
        print(f"RSEQ {key} {season}")
        if st:
            cols = [c for c in COLS if c in st[0]]
            body = []
            for s in st:
                r = [num(s[c]) for c in cols]
                gf, ga = num(s.get("BP", "")), num(s.get("BC", ""))
                body.append([season, *r, gf - ga if isinstance(gf, int) and isinstance(ga, int) else None])
            write_csv(out / "standings.csv", ["season", *[COLS[c] for c in cols], "goal_diff"], body)
        if ms:
            write_csv(out / "matches.csv", ["season", "date", "time", "home", "away", "home_goals", "away_goals", "venue"],
                      [[season, *r] for r in ms])


if __name__ == "__main__":
    main()

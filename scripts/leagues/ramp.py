"""Leagues on the RAMP InterActive platform, via each association's official CSV schedule export.

    apdl   Alberta Player Development League (youth U13-U17)  apdl.albertasoccer.com
    mmsl   Manitoba Major Soccer League (adult)                 mmsl.ca
    sask   Saskatchewan Soccer: Prairies Premier League, Prairie Soccer League, EXCEL
                                                                sasksoccer.com

Each site's master schedule page offers "Export to CSV" (one file per season, whole
association, final scores included). The season list only appears once the page's live
(Blazor) connection loads, so it is read once per site with render_live.mjs.
Youth: team-level results only. Standings are computed from the official results.

    venv/bin/python -m scripts.leagues.ramp [--site apdl] [--last 3]
"""
from __future__ import annotations

import argparse
import csv
import html
import io
import re
import subprocess
from collections import defaultdict
from pathlib import Path

from scripts.leagues.common import CACHE, DATA, USER_AGENT, fetch, write_csv

SITES = {
    "apdl": ("Alberta Player Development League", "AB", "https://apdl.albertasoccer.com", "youth"),
    "mmsl": ("Manitoba Major Soccer League", "MB", "https://mmsl.ca", "senior"),
    "sask": ("Saskatchewan Soccer Association leagues", "SK", "https://sasksoccer.com", "mixed"),
}
import os
import shutil

_NVM_NODE = Path.home() / ".nvm/versions/node/v22.14.0/bin/node"
NODE = Path(os.environ.get("NODE_BIN") or (_NVM_NODE if _NVM_NODE.exists() else shutil.which("node") or "node"))
RENDER = Path(__file__).with_name("render_live.mjs")


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


def live_page(url: str) -> str:
    key = CACHE / ("live_" + re.sub(r"[^a-z0-9]+", "_", url.lower())[-120:] + ".html")
    if key.exists():
        return key.read_text(errors="ignore")
    fetch(url)  # robots check + politeness clock, and warms nothing else
    out = subprocess.run([str(NODE), str(RENDER), url, USER_AGENT, "30000"], capture_output=True, text=True, timeout=120).stdout
    if not out.strip():
        raise RuntimeError(f"live render failed for {url}")
    key.write_text(out)
    return out


def seasons_and_assoc(base: str) -> tuple[str, dict[str, str]]:
    home = fetch(base + "/")
    sched = re.search(r'href="(/(?:division|category)/[^"]*masterschedule)"', home)
    if not sched:
        raise RuntimeError(f"no schedule link on {base}")
    page = live_page(base + sched.group(1))
    assoc = re.search(r"/calendar/master-schedule/(\d+)\.csv", page)
    sel = re.search(r"<select[^>]*>((?:\s*<option[^>]*>[^<]*</option>)+)", page)
    if not assoc or not sel:
        raise RuntimeError(f"no CSV export / season list on {base}")
    opts = dict(re.findall(r'<option[^>]*value="(\d+)"[^>]*>\s*([^<]+?)\s*</option>', sel.group(1)))
    return assoc.group(1), {sid: html.unescape(name) for sid, name in opts.items()}


EVENT = re.compile(r"^(?:(?P<div>[^:]+):\s*)?(?P<home>.+?)\s+vs\.?\s+(?P<away>.+)$")
SCORE = re.compile(r"Final:\s*(\d+)\s*-\s*(\d+)")


def season_games(base: str, assoc: str, sid: str) -> list[dict]:
    raw = fetch(f"{base}/calendar/master-schedule/{assoc}.csv?SID={sid}&TZ=America%2FToronto", max_age_s=7 * 86400)
    out = []
    for r in csv.DictReader(io.StringIO(raw.lstrip("\ufeff"))):
        m = EVENT.match((r.get("Event") or "").strip())
        if not m:
            continue  # holidays, meetings, etc.
        s = SCORE.search(r.get("Details") or "")
        out.append({
            "date": r.get("Date"), "time": r.get("Start Time"), "division": (m.group("div") or "").strip(),
            "home": m.group("home").strip(), "away": m.group("away").strip(),
            "home_goals": int(s.group(1)) if s else None, "away_goals": int(s.group(2)) if s else None,
            "venue": (r.get("Location") or "").split(",")[0].strip(), "status": "FINISHED" if s else (r.get("Status") or ""),
        })
    return out


def table(games: list[dict]) -> list[list]:
    t: dict[tuple, dict] = defaultdict(lambda: dict(p=0, w=0, d=0, l=0, gf=0, ga=0))
    for g in games:
        if g["home_goals"] is None:
            continue
        for team, gf, ga in ((g["home"], g["home_goals"], g["away_goals"]), (g["away"], g["away_goals"], g["home_goals"])):
            r = t[(g["division"], team)]
            r["p"] += 1; r["gf"] += gf; r["ga"] += ga
            r["w" if gf > ga else "d" if gf == ga else "l"] += 1
    rows = []
    for div in sorted({k[0] for k in t}):
        teams = sorted(((k[1], v) for k, v in t.items() if k[0] == div),
                       key=lambda x: (-(3 * x[1]["w"] + x[1]["d"]), -(x[1]["gf"] - x[1]["ga"]), -x[1]["gf"], x[0]))
        for pos, (team, v) in enumerate(teams, 1):
            rows.append([div, pos, team, v["p"], v["w"], v["d"], v["l"], v["gf"], v["ga"], v["gf"] - v["ga"], 3 * v["w"] + v["d"]])
    return rows


def run(key: str, last: int) -> None:
    name, region, base, _ = SITES[key]
    assoc, seasons = seasons_and_assoc(base)
    for sid, sname in list(seasons.items())[-last:] if last else seasons.items():
        games = season_games(base, assoc, sid)
        if not games:
            continue
        out = DATA / "ramp" / key / _slug(sname)
        print(f"{name} {sname}: {len(games)} games")
        write_csv(out / "matches.csv", ["season", "division", "date", "time", "home", "away", "home_goals", "away_goals", "status", "venue"],
                  [[sname, g["division"], g["date"], g["time"], g["home"], g["away"], g["home_goals"], g["away_goals"], g["status"], g["venue"]]
                   for g in sorted(games, key=lambda g: (g["date"] or "", g["time"] or ""))])
        st = table(games)
        if st:
            write_csv(out / "standings.csv", ["season", "group", "position", "team", "played", "wins", "draws", "losses",
                                              "goals_for", "goals_against", "goal_diff", "points"],
                      [[sname, *r] for r in st])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", choices=[*SITES, "all"], default="all")
    ap.add_argument("--last", type=int, default=0, help="only the last N seasons in the site's list (0 = all)")
    a = ap.parse_args()
    for key in SITES if a.site == "all" else [a.site]:
        try:
            run(key, a.last)
        except Exception as e:  # one site failing must not stop the others
            print(f"{key}: FAILED {e}")


if __name__ == "__main__":
    main()

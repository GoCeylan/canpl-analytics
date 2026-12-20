"""Provincial Premier Soccer Leagues (tier 3+, adult and U-20), from each league's own site:

    bc  British Columbia Premier League  bcplsoccer.ca   (ex-League1 BC)
    on  Ontario Premier League 1/2/3, U-20, cups, pro/rel   oplsoccer.ca  (ex-League1 Ontario)
    ab  Alberta Premier League           aplsoccer.ca    (ex-League1 Alberta)

All three sites expose their schedule data through the same WordPress endpoint
(`admin-ajax.php?action=aca_ajax_get_stored_data`), the request their public Schedules &
Standings pages make. We do NOT call the underlying COMET/Analyticom API with the keys the
sites embed; those are for the sites' own use.

Standings: every competition and season (cheap). Matches: the endpoint serves one date per
competition, so we walk the season window day by day, only for competitions asked for with
--matches; past days are cached forever, so each day is fetched once, ever.
Team-level only: no player data (U-20 squads include minors).

    venv/bin/python -m scripts.leagues.psl --site on --seasons 2026
    venv/bin/python -m scripts.leagues.psl --site on --seasons 2026 --matches "Premier League 1"
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import date, datetime, timedelta, timezone

from scripts.leagues.common import DATA, fetch, write_csv

SITES = {
    "bc": ("bcpl", "https://bcplsoccer.ca"),
    "on": ("opl", "https://oplsoccer.ca"),
    "ab": ("apl", "https://aplsoccer.ca"),
}
WINDOW = ((3, 15), (11, 15))


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower().replace("'", "")).strip("_")


class Site:
    def __init__(self, key: str):
        self.prefix, base = SITES[key]
        self.ajax = f"{base}/wp-admin/admin-ajax.php"

    def ask(self, args: dict, *, permanent: bool = False) -> dict:
        data = {"action": "aca_ajax_get_stored_data", **{f"args[0][{k}]": v for k, v in args.items()}}
        raw = fetch(self.ajax, data=data, max_age_s=10**10 if permanent else 6 * 3600)
        return json.loads(raw).get("data") or {}

    def competitions(self) -> list[dict]:
        return self.ask({"key": "competitions", "type": "has_seasons"}).get("competitions") or []

    def standings(self, comp_id: int, season: str) -> list[dict]:
        args = {"key": "standings", "type": "specific", "competition": comp_id, "season": season}
        return self.ask(args).get("standings") or []

    def matches(self, comp_id: int, season: str, year: int, expected: int | None = None) -> list[dict]:
        """Walk the season day by day. If the standings say how many games were played
        (expected), stop as soon as that many finished games have been found."""
        out, d = [], date(year, *WINDOW[0])
        end = min(date(year, *WINDOW[1]), date.today())
        while d <= end:
            args = {"key": "matches", "type": "specific", "date": d.isoformat(), "competition": comp_id, "season": season}
            out += self.ask(args, permanent=d < date.today() - timedelta(days=3)).get("matches") or []
            if expected and sum(1 for m in out if m.get("liveStatus") == "PLAYED") >= expected:
                break
            d += timedelta(days=1)
        return out


def run(site_key: str, seasons: list[str], match_filters: list[str]) -> None:
    site = Site(site_key)
    for comp in site.competitions():
        for season in [s for s in comp.get("seasons_order") or [] if s]:
            if not any(season.startswith(s) for s in seasons):
                continue
            out = DATA / site.prefix / _slug(comp["name"]) / _slug(season)
            print(f"{comp['name']} {season}")
            st = sorted(site.standings(comp["id"], season), key=lambda r: (r.get("name") or "", r.get("position") or 99))
            if st:
                write_csv(out / "standings.csv",
                          ["competition", "season", "group", "position", "team", "played", "wins", "draws", "losses",
                           "goals_for", "goals_against", "goal_diff", "points"],
                          [[comp["name"], season, r.get("name"), r.get("position"), r.get("club"), r.get("matches"),
                            r.get("wins"), r.get("draws"), r.get("losses"), r.get("goalsFor"), r.get("goalsAgainst"),
                            r.get("goalDifference"), r.get("points")] for r in st])
            if not any(f.lower() in comp["name"].lower() for f in match_filters):
                continue
            rows = []
            played = sum(int(r.get("matches") or 0) for r in st)
            expected = played // 2 if played and "playoff" not in comp["name"].lower() else None
            for m in site.matches(comp["id"], season, int(season[:4]), expected):
                ts = datetime.fromtimestamp(m["dateTimeUTC"] / 1000, tz=timezone.utc)
                h, a = m.get("homeTeamResult") or {}, m.get("awayTeamResult") or {}
                rows.append([comp["name"], season, m["id"], ts.isoformat(), m["homeTeam"]["name"], m["awayTeam"]["name"],
                             h.get("current"), a.get("current"), h.get("half"), a.get("half"),
                             m.get("liveStatus"), (m.get("facility") or {}).get("name")])
            if rows:
                write_csv(out / "matches.csv",
                          ["competition", "season", "match_id", "kickoff_utc", "home", "away", "home_goals", "away_goals",
                           "home_ht", "away_ht", "status", "venue"], sorted(rows, key=lambda r: r[3]))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", choices=[*SITES, "all"], default="all")
    ap.add_argument("--seasons", nargs="+", default=[str(date.today().year)])
    ap.add_argument("--matches", nargs="*", default=[], help="collect matches for competitions whose name contains any of these")
    a = ap.parse_args()
    for key in SITES if a.site == "all" else [a.site]:
        run(key, a.seasons, a.matches)


if __name__ == "__main__":
    main()

"""Bundle every collected league dataset into data/leagues/index.json for the API.

One file so Vercel's single-function bundle picks it up with a static require.

    venv/bin/python -m scripts.leagues.build_index
"""
from __future__ import annotations

import csv
import json
import re
from datetime import datetime, timezone

from scripts.leagues.common import DATA, num

ORGS = {
    "nsl": {"organization": "Northern Super League", "province": "National", "source": "https://www.nsl.ca"},
    "bcpl": {"organization": "British Columbia Premier League", "province": "BC", "source": "https://bcplsoccer.ca"},
    "opl": {"organization": "Ontario Premier League", "province": "ON", "source": "https://oplsoccer.ca"},
    "apl": {"organization": "Alberta Premier League", "province": "AB", "source": "https://aplsoccer.ca"},
}
USPORTS = {
    "oua": ("Ontario University Athletics", "ON", "https://www.oua.ca"),
    "canadawest": ("Canada West", "West", "https://www.canadawest.org"),
    "aus": ("Atlantic University Sport", "Atlantic", "https://www.atlanticuniversitysport.com"),
    "pacwest": ("PACWEST", "BC", "https://www.pacwestbc.ca"),
    "acac": ("Alberta Colleges Athletic Conference", "AB", "https://acac.ab.ca"),
    "ocaa": ("Ontario Colleges Athletic Association", "ON", "https://www.ocaa.com"),
    "acaa": ("Atlantic Collegiate Athletic Association", "Atlantic", "https://www.acaa.ca"),
}
COLLEGE_CONFS = {"pacwest", "acac", "ocaa", "acaa"}


def describe(org: str, comp_slug: str) -> dict:
    s = comp_slug
    gender = "women" if "women" in s or org == "nsl" else "men"
    age_group = "U20" if "u20" in s or "u_20" in s else "senior"
    kind = "playoffs" if "playoff" in s or "pro_rel" in s or "crossover" in s else "cup" if "cup" in s else "league"
    if org == "nsl":
        tier = 1
    elif org == "opl":
        tier = 3 if "league_1" in s else 4 if "league_2" in s else 5 if ("league_3" in s or "opl_3" in s) else 3
    else:
        tier = 3
    return {"gender": gender, "age_group": age_group, "kind": kind, "tier": tier if age_group == "senior" else None}


def read(path) -> list[dict]:
    with path.open() as f:
        return [{k: num(v) if isinstance(v, str) else v for k, v in row.items()} for row in csv.DictReader(f)]


def main() -> None:
    leagues: dict[str, dict] = {}
    for f in sorted(DATA.rglob("*.csv")):
        rel = f.relative_to(DATA).parts
        org = rel[0]
        if org == "usports":
            conf, gender = rel[1].rsplit("_", 1)
            cname, region, src = USPORTS[conf]
            rows = read(f)
            if not rows:
                continue
            college = conf in COLLEGE_CONFS
            org_name = "CCAA" if college else "U SPORTS"
            lid = f"{org_name.lower().replace(' ', '')}-{conf}-{gender}"
            lg = leagues.setdefault(lid, {
                "id": lid, "name": f"{org_name} {cname} ({gender})", "organization": org_name, "province": region,
                "source": src, "gender": gender, "age_group": "college" if college else "university", "kind": "league",
                "tier": None, "seasons": {},
            })
            lg["seasons"].setdefault(rel[2], {})[f.stem] = rows
            continue
        if org == "ramp":
            site = rel[1]
            rows = read(f)
            if not rows:
                continue
            meta = {
                "apdl": ("Alberta Player Development League", "AB", "https://apdl.albertasoccer.com", "youth"),
                "mmsl": ("Manitoba Major Soccer League", "MB", "https://mmsl.ca", "senior"),
                "sask": ("Saskatchewan Soccer leagues (Prairies Premier League, PSL, EXCEL)", "SK", "https://sasksoccer.com", "mixed"),
            }[site]
            lid = f"ramp-{site}"
            lg = leagues.setdefault(lid, {
                "id": lid, "name": meta[0], "organization": meta[0].split(" (")[0], "province": meta[1], "source": meta[2],
                "gender": "both", "age_group": meta[3], "kind": "league", "tier": None, "seasons": {},
            })
            lg["seasons"].setdefault(rel[2], {})[f.stem] = rows
            continue
        if org == "rseq":
            key = rel[1]
            rows = read(f)
            if not rows:
                continue
            level = "college" if key.startswith("college") else "university"
            gender = key.rsplit("_", 1)[1]
            label = {
                "university_men": "University (men)", "university_women": "University (women)",
                "university_indoor_men": "University indoor (men)", "university_indoor_women": "University indoor (women)",
                "college_d1_men": "College D1, CEGEP (men)", "college_d1_women": "College D1, CEGEP (women)",
            }.get(key) or (lambda m: f"College {m[2].upper() if m[2].startswith('d') else m[2]}, "
                                     f"{'Nord-Est' if m[1] == 'ne' else 'Sud-Ouest'} ({m[3]})")(re.match(r"college_(ne|so)_(\w+?)_(men|women)$", key) or [key, "", key, ""])
            lid = f"rseq-{key}".replace("_", "-")
            lg = leagues.setdefault(lid, {
                "id": lid, "name": f"RSEQ {label}", "organization": "RSEQ", "province": "QC",
                "source": "https://www.rseq-stats.ca", "gender": gender, "age_group": level,
                "kind": "futsal" if "futsal" in key else "indoor" if "indoor" in key else "league", "tier": None, "seasons": {},
            })
            lg["seasons"].setdefault(rel[2], {})[f.stem] = rows
            continue
        if org not in ORGS:
            continue
        if org == "nsl":
            comp_slug, season, dataset = "nsl", rel[1], f.stem
        else:
            comp_slug, season, dataset = rel[1], rel[2], f.stem
        rows = read(f)
        if not rows:
            continue
        lid = "nsl" if org == "nsl" else f"{org}-{comp_slug}".replace("_", "-")
        name = "Northern Super League" if org == "nsl" else rows[0].get("competition") or comp_slug
        lg = leagues.setdefault(lid, {"id": lid, "name": name, **ORGS[org], **describe(org, comp_slug), "seasons": {}})
        lg["seasons"].setdefault(str(season), {})[dataset] = rows
    out = {
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "notes": "Collected from each league's official public pages. Team-level only below the pro tier.",
        "leagues": sorted(leagues.values(), key=lambda l: (l["tier"] or 9, l["province"], l["name"])),
    }
    (DATA / "index.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    n = sum(len(r) for l in leagues.values() for s in l["seasons"].values() for r in s.values())
    print(f"index.json: {len(leagues)} competitions, {n} rows")


if __name__ == "__main__":
    main()

"""Shared, polite HTTP fetching for league collectors.

Rules every collector follows:
- Only a league's own official site or platform, never third-party aggregators.
- robots.txt is checked before every new host and obeyed (including Crawl-delay).
- At least MIN_DELAY seconds between requests to the same host.
- Responses are cached on disk, so re-runs don't hit the site again.
- Youth (minor) competitions are collected at team level only: no player rows.
"""
from __future__ import annotations

import csv
import hashlib
import html
import re
import time
import urllib.robotparser
from pathlib import Path
from urllib.parse import urlparse

import requests

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "leagues"
CACHE = ROOT / ".cache" / "leagues"
USER_AGENT = "canadasoccerapi-collector/1.0 (+https://canadasoccerapi.com)"
MIN_DELAY = 3.0

# Hosts served by one platform share a rate limit, so they share one politeness clock.
PRESTO_HOSTS = {
    "www.oua.ca", "www.canadawest.org", "www.atlanticuniversitysport.com", "en.usports.ca",
    "www.ccaa.ca", "www.pacwestbc.ca", "acac.ab.ca", "www.ocaa.com", "www.acaa.ca",
}
PLATFORM_DELAY = {"presto": 15.0}


def _clock(host: str) -> str:
    return "presto" if host in PRESTO_HOSTS else host


_robots: dict[str, urllib.robotparser.RobotFileParser] = {}
_last_hit: dict[str, float] = {}


class Disallowed(Exception):
    pass


def _robots_for(url: str) -> urllib.robotparser.RobotFileParser:
    p = urlparse(url)
    base = f"{p.scheme}://{p.netloc}"
    if base not in _robots:
        rp = urllib.robotparser.RobotFileParser()
        try:
            r = requests.get(f"{base}/robots.txt", headers={"User-Agent": USER_AGENT}, timeout=20)
            rp.parse(r.text.splitlines() if r.status_code == 200 else [])
        except requests.RequestException:
            rp.parse([])
        _robots[base] = rp
    return _robots[base]


def fetch(url: str, *, max_age_s: float = 6 * 3600, data: dict | None = None) -> str:
    """GET (or POST form `data`, exactly as the site's own page does) politely; cached for max_age_s."""
    CACHE.mkdir(parents=True, exist_ok=True)
    ident = url + ("?" + "&".join(f"{k}={v}" for k, v in sorted(data.items())) if data else "")
    key = CACHE / (hashlib.sha1(ident.encode()).hexdigest() + ".html")
    if key.exists() and time.time() - key.stat().st_mtime < max_age_s:
        return key.read_text(errors="ignore")

    rp = _robots_for(url)
    if not rp.can_fetch(USER_AGENT, url):
        raise Disallowed(f"robots.txt disallows {url}")
    host = _clock(urlparse(url).netloc)
    delay = max(MIN_DELAY, float(rp.crawl_delay(USER_AGENT) or 0), PLATFORM_DELAY.get(host, 0))
    wait = _last_hit.get(host, 0) + delay - time.time()
    if wait > 0:
        time.sleep(wait)
    for attempt in range(2):
        if data is None:
            r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=30)
        else:
            r = requests.post(url, data=data, headers={"User-Agent": USER_AGENT}, timeout=30)
        _last_hit[host] = time.time()
        r.raise_for_status()
        if r.text.strip():
            break
        time.sleep(max(delay * 4, 60))  # empty body = throttled: back off, then retry once
    else:
        raise RuntimeError(f"empty response from {url}")
    key.write_text(r.text)
    return r.text


def text(fragment: str) -> str:
    """HTML fragment -> clean single-line text."""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def table_rows(page: str) -> list[list[str]]:
    """Every <tr> in the page as a list of cell texts (th and td)."""
    rows = []
    for tr in re.findall(r"<tr\b[^>]*>(.*?)</tr>", page, flags=re.S):
        cells = re.findall(r"<t[hd]\b[^>]*>(.*?)</t[hd]>", tr, flags=re.S)
        rows.append([text(c) for c in cells])
    return rows


def write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    print(f"  wrote {path.relative_to(ROOT)} ({len(rows)} rows)")


def num(v: str):
    """'1,137' -> 1137, '93%' -> 93.0, '-' -> None."""
    v = v.replace(",", "").replace("%", "").strip()
    if v in ("", "-", "—"):
        return None
    try:
        return int(v)
    except ValueError:
        try:
            return float(v)
        except ValueError:
            return v


CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def render(url: str, *, max_age_s: float = 6 * 3600) -> str:
    """Like fetch(), for pages that fill their tables with JavaScript: headless Chrome DOM dump."""
    import shutil
    import subprocess

    CACHE.mkdir(parents=True, exist_ok=True)
    key = CACHE / (hashlib.sha1(("render:" + url).encode()).hexdigest() + ".html")
    if key.exists() and time.time() - key.stat().st_mtime < max_age_s:
        return key.read_text(errors="ignore")
    rp = _robots_for(url)
    if not rp.can_fetch(USER_AGENT, url):
        raise Disallowed(f"robots.txt disallows {url}")
    host = urlparse(url).netloc
    wait = _last_hit.get(host, 0) + max(MIN_DELAY, float(rp.crawl_delay(USER_AGENT) or 0)) - time.time()
    if wait > 0:
        time.sleep(wait)
    chrome = shutil.which("google-chrome") or shutil.which("chromium") or CHROME
    out = subprocess.run(
        [chrome, "--headless=new", "--disable-gpu", "--virtual-time-budget=20000",
         f"--user-agent={USER_AGENT}", "--dump-dom", url],
        capture_output=True, text=True, timeout=120,
    ).stdout
    _last_hit[host] = time.time()
    if not out.strip():
        raise RuntimeError(f"empty render of {url}")
    key.write_text(out)
    return out

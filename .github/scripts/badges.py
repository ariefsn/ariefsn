"""Write shields.io endpoint badges (JSON) for package download counts.

Usage: python3 badges.py <output-dir>

Counts are fetched straight from npm, pub.dev, Open VSX and Docker Hub once a
day, so the README badges never hit shields.io's upstream rate limits. If a
source is down, the previous badge is kept (read from PREVIOUS_URL, the
published output branch), so a bad day never blanks a badge.
Standard library only.
"""

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

UA = {"User-Agent": "readme-badges"}

NPM = "https://api.npmjs.org/downloads/point/last-month/"


def get_json(url: str):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def npm(pkg: str):
    return lambda: get_json(NPM + pkg)["downloads"]


def pub(pkg: str):
    return lambda: get_json(f"https://pub.dev/api/packages/{pkg}/score")["downloadCount30Days"]


def openvsx(ns: str, ext: str):
    return lambda: get_json(f"https://open-vsx.org/api/{ns}/{ext}")["downloadCount"]


def docker(repo: str):
    return lambda: get_json(f"https://hub.docker.com/v2/repositories/{repo}/")["pull_count"]


# name -> (label, color, logo, fetcher)
BADGES = {
    "npm-svelte-use": ("dl/mo", "cb3837", "npm", npm("@ariefsn/svelte-use")),
    "npm-svelte-video-editor": ("dl/mo", "cb3837", "npm", npm("@ariefsn/svelte-video-editor")),
    "npm-sveltekit-proxy": ("dl/mo", "cb3837", "npm", npm("sveltekit-proxy")),
    "pub-alfurqan": ("dl/mo", "0175c2", "dart", pub("alfurqan")),
    "openvsx-komit": ("downloads", "a371f7", "", openvsx("ariefsn", "komit")),
    "openvsx-ibadah": ("downloads", "a371f7", "", openvsx("ariefsn", "ibadah")),
    "docker-surat": ("pulls", "2496ed", "docker", docker("ariefsn/surat")),
    "docker-html-to-pdf": ("pulls", "2496ed", "docker", docker("ariefsn/html-to-pdf")),
}


def short(n: int) -> str:
    for size, unit in ((1_000_000, "M"), (1_000, "k")):
        if n >= size:
            v = f"{n / size:.1f}".rstrip("0").rstrip(".")
            return v + unit
    return str(n)


def previous(name: str) -> dict | None:
    base = os.environ.get("PREVIOUS_URL")
    if not base:
        return None
    try:
        return get_json(f"{base}/{urllib.parse.quote(name)}.json")
    except (urllib.error.URLError, ValueError):
        return None


def main() -> None:
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    for name, (label, color, logo, fetch) in BADGES.items():
        try:
            badge = {"schemaVersion": 1, "label": label, "message": short(int(fetch())),
                     "color": color}
            if logo:
                badge |= {"namedLogo": logo, "logoColor": "white"}
        except (urllib.error.URLError, KeyError, ValueError, TypeError) as e:
            print(f"{name}: {e}, keeping previous value", file=sys.stderr)
            badge = previous(name) or {"schemaVersion": 1, "label": label,
                                       "message": "n/a", "color": "lightgrey"}
        with open(os.path.join(out, f"{name}.json"), "w", encoding="utf-8") as f:
            json.dump(badge, f)
        print(name, badge["message"])


if __name__ == "__main__":
    main()

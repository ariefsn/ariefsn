"""Render a GitLab contribution heatmap SVG, keeping an all-time history.

Usage: python3 gitlab_activity.py <gitlab-username> <output.svg> <history.json>

Data sources, merged into <history.json> on every run:
- the public calendar.json (last 12 months, same numbers as the profile page);
- once, a backfill from the Events API (GitLab keeps ~3 years of events),
  when GITLAB_READ_TOKEN (scope read_api) is set;
- the previous history, read from HISTORY_URL (the published output branch).

Standard library only, so it runs on a bare GitHub Actions runner.
"""

import json
import os
import sys
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from html import escape

BG = "#0b1020"
TEXT = "#a9b1d6"
MUTED = "#565f89"
ACCENT = "#ff8a3d"
LEVELS = ["#161b22", "#3b1a10", "#7a2a0d", "#c43400", "#ff3e00"]

CELL, GAP = 11, 3
STEP = CELL + GAP
PAD = 24
WEEKS = 53


UA = {"User-Agent": "readme-activity"}


def get_json(url: str, headers: dict | None = None):
    req = urllib.request.Request(url, headers={**UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r), r.headers


def fetch_calendar(user: str) -> dict[date, int]:
    raw, _ = get_json(f"https://gitlab.com/users/{user}/calendar.json")
    return {date.fromisoformat(k): int(v) for k, v in raw.items()}


def fetch_events(user: str, token: str) -> dict[date, int]:
    """Count events per day, as far back as GitLab still keeps them."""
    after = (date.today() - timedelta(days=3 * 365 + 7)).isoformat()
    counts: dict[date, int] = {}
    page = 1
    while page:
        url = (f"https://gitlab.com/api/v4/users/{user}/events"
               f"?per_page=100&page={page}&after={after}&sort=desc")
        events, headers = get_json(url, {"PRIVATE-TOKEN": token})
        for e in events:
            # Profile calendar counts in the user's local time; Indonesia is UTC+7.
            ts = datetime.fromisoformat(e["created_at"].replace("Z", "+00:00"))
            d = ts.astimezone(timezone(timedelta(hours=7))).date()
            counts[d] = counts.get(d, 0) + 1
        nxt = headers.get("X-Next-Page")
        page = int(nxt) if nxt else 0
    return counts


def load_history(url: str | None) -> dict:
    if not url:
        return {"days": {}, "backfilled": False}
    try:
        data, _ = get_json(url)
        return data
    except (urllib.error.HTTPError, urllib.error.URLError, ValueError):
        return {"days": {}, "backfilled": False}


def collect(user: str, history_path: str) -> dict[date, int]:
    hist = load_history(os.environ.get("HISTORY_URL"))
    days = {date.fromisoformat(k): int(v) for k, v in hist.get("days", {}).items()}

    token = os.environ.get("GITLAB_READ_TOKEN")
    if token and not hist.get("backfilled"):
        for d, c in fetch_events(user, token).items():
            days[d] = max(days.get(d, 0), c)
        hist["backfilled"] = True

    # Inside its window the calendar is the source of truth, zeros included.
    cal = fetch_calendar(user)
    window_start = date.today() - timedelta(days=365)
    for d in [d for d in days if d >= window_start]:
        days[d] = 0
    days.update(cal)

    hist["days"] = {d.isoformat(): c for d, c in sorted(days.items()) if c > 0}
    with open(history_path, "w", encoding="utf-8") as f:
        json.dump(hist, f, indent=0)
    return {d: c for d, c in days.items() if c > 0}


def streaks(days: list[date], data: dict[date, int]) -> tuple[int, int]:
    longest = run = 0
    for d in days:
        run = run + 1 if data.get(d, 0) else 0
        longest = max(longest, run)
    # Current streak: today may still be empty without breaking it.
    current = 0
    i = len(days) - 1
    if i >= 0 and not data.get(days[i], 0):
        i -= 1
    while i >= 0 and data.get(days[i], 0):
        current += 1
        i -= 1
    return current, longest


def level(count: int, cuts: list[int]) -> int:
    if count <= 0:
        return 0
    for i, c in enumerate(cuts, start=1):
        if count <= c:
            return i
    return 4


def render(user: str, data: dict[date, int]) -> str:
    today = date.today()
    # Grid starts on the Sunday 52 weeks back, ends today.
    start = today - timedelta(days=(today.weekday() + 1) % 7) - timedelta(weeks=WEEKS - 1)
    days = [start + timedelta(n) for n in range((today - start).days + 1)]

    counts = sorted(v for d, v in data.items() if v > 0 and d >= start)
    if counts:
        cuts = [counts[int(len(counts) * q) - 1 if int(len(counts) * q) else 0] for q in (0.25, 0.5, 0.75)]
    else:
        cuts = [1, 2, 3]

    first = min(data) if data else today
    all_days = [first + timedelta(n) for n in range((today - first).days + 1)]
    total = sum(data.values())
    year = sum(data.get(d, 0) for d in days)
    current, longest = streaks(all_days, data)

    grid_w = WEEKS * STEP - GAP
    width = PAD * 2 + 28 + grid_w
    stats_h = 64
    grid_top = PAD + stats_h + 18
    height = grid_top + 7 * STEP - GAP + 40

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="GitLab contributions">',
        "<style>text{font-family:-apple-system,'Segoe UI',Helvetica,Arial,sans-serif}</style>",
        f'<rect width="{width}" height="{height}" rx="8" fill="{BG}"/>',
    ]

    stats = [
        (f"{total:,}", f"Total since {first.strftime('%b %Y')}"),
        (f"{year:,}", "Last 12 months"),
        (f"{current} day{'s' if current != 1 else ''}", "Current streak"),
        (f"{longest} day{'s' if longest != 1 else ''}", "Longest streak"),
    ]
    col = (width - PAD * 2) / len(stats)
    for i, (value, label) in enumerate(stats):
        cx = PAD + col * i + col / 2
        color = ACCENT if i == 2 else TEXT
        out.append(f'<text x="{cx:.1f}" y="{PAD + 26}" text-anchor="middle" font-size="22" '
                   f'font-weight="700" fill="{color}">{escape(value)}</text>')
        out.append(f'<text x="{cx:.1f}" y="{PAD + 48}" text-anchor="middle" font-size="12" '
                   f'fill="{MUTED}">{label}</text>')

    gx = PAD + 28
    for row, name in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        out.append(f'<text x="{PAD}" y="{grid_top + row * STEP + CELL - 1}" font-size="10" '
                   f'fill="{MUTED}">{name}</text>')

    last_month = None
    for n, d in enumerate(days):
        week, dow = divmod(n, 7)
        x, y = gx + week * STEP, grid_top + dow * STEP
        if dow == 0 and d.month != last_month and week < WEEKS - 1:
            out.append(f'<text x="{x}" y="{grid_top - 6}" font-size="10" fill="{MUTED}">'
                       f'{d.strftime("%b")}</text>')
            last_month = d.month
        c = data.get(d, 0)
        out.append(f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="2" '
                   f'fill="{LEVELS[level(c, cuts)]}"><title>{c} on {d.isoformat()}</title></rect>')

    ly = grid_top + 7 * STEP + 12
    out.append(f'<text x="{gx}" y="{ly + 9}" font-size="10" fill="{MUTED}">'
               f'gitlab.com/{escape(user)} · last 12 months</text>')
    lx = gx + grid_w - 5 * STEP - 62
    out.append(f'<text x="{lx}" y="{ly + 9}" font-size="10" fill="{MUTED}">Less</text>')
    for i, color in enumerate(LEVELS):
        out.append(f'<rect x="{lx + 30 + i * STEP}" y="{ly}" width="{CELL}" height="{CELL}" '
                   f'rx="2" fill="{color}"/>')
    out.append(f'<text x="{lx + 34 + 5 * STEP}" y="{ly + 9}" font-size="10" fill="{MUTED}">More</text>')

    out.append("</svg>")
    return "\n".join(out)


def main() -> None:
    user, path, history_path = sys.argv[1], sys.argv[2], sys.argv[3]
    svg = render(user, collect(user, history_path))
    with open(path, "w", encoding="utf-8") as f:
        f.write(svg + "\n")


if __name__ == "__main__":
    main()

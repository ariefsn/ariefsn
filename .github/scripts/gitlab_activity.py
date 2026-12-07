"""Render a GitLab contribution heatmap SVG from the public calendar.json.

Usage: python3 gitlab_activity.py <gitlab-username> <output.svg>
Standard library only, so it runs on a bare GitHub Actions runner.
"""

import json
import sys
import urllib.request
from datetime import date, timedelta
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


def fetch(user: str) -> dict[date, int]:
    url = f"https://gitlab.com/users/{user}/calendar.json"
    req = urllib.request.Request(url, headers={"User-Agent": "readme-activity"})
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = json.load(r)
    return {date.fromisoformat(k): int(v) for k, v in raw.items()}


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

    total = sum(data.get(d, 0) for d in days)
    active = sum(1 for d in days if data.get(d, 0))
    current, longest = streaks(days, data)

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
        (f"{total:,}", "Contributions"),
        (str(active), "Active days"),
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
    user, path = sys.argv[1], sys.argv[2]
    svg = render(user, fetch(user))
    with open(path, "w", encoding="utf-8") as f:
        f.write(svg + "\n")


if __name__ == "__main__":
    main()

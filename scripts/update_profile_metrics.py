#!/usr/bin/env python3
"""Build profile README SVGs from GitHub's public REST API."""
import datetime as dt
import html
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

USER = os.environ.get("GITHUB_REPOSITORY_OWNER", "GlebVoronkov03")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
OUT = Path("assets/generated")
OUT.mkdir(parents=True, exist_ok=True)
HEADERS = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "profile-metrics"}
if TOKEN:
    HEADERS["Authorization"] = f"Bearer {TOKEN}"

def api(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.load(response)

def get_repos():
    repos = []
    for page in range(1, 4):
        batch = api(f"https://api.github.com/users/{USER}/repos?type=owner&per_page=100&page={page}")
        if not batch:
            break
        repos.extend(r for r in batch if not r.get("private") and not r.get("fork") and not r.get("archived"))
        if len(batch) < 100:
            break
    return repos

def repo_languages(repo):
    try:
        return api(repo["languages_url"])
    except Exception as exc:
        print(f"Skipping languages for {repo['full_name']}: {exc}")
        return {}

def search_count(query):
    url = "https://api.github.com/search/commits?" + urllib.parse.urlencode({"q": query, "per_page": 1})
    try:
        return int(api(url).get("total_count", 0))
    except Exception as exc:
        print(f"Search failed for {query}: {exc}")
        return None

def svg_start(width, height, title):
    return [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{html.escape(title)}">',
            '<style>text{font-family:Inter,-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif}.muted{fill:#9ca3af}.value{fill:#f3f4f6;font-weight:700}.label{fill:#a1a1aa;font-size:12px}.title{fill:#f9fafb;font-size:16px;font-weight:700}</style>',
            '<rect width="100%" height="100%" rx="14" fill="#111827" stroke="#374151"/>']

def write_svg(name, parts):
    parts.append("</svg>")
    (OUT / name).write_text("\n".join(parts), encoding="utf-8")

def main():
    today = dt.datetime.now(dt.timezone.utc).date()
    repos = get_repos()
    languages = Counter()
    stars = sum(r.get("stargazers_count", 0) for r in repos)
    forks = sum(r.get("forks_count", 0) for r in repos)
    for repo in repos:
        for lang, size in repo_languages(repo).items():
            languages[lang] += int(size)

    months = []
    for offset in range(11, -1, -1):
        first = (today.replace(day=1) - dt.timedelta(days=offset * 28)).replace(day=1)
        if first.month == 12:
            next_month = dt.date(first.year + 1, 1, 1)
        else:
            next_month = dt.date(first.year, first.month + 1, 1)
        last = next_month - dt.timedelta(days=1)
        count = search_count(f"author:{USER} committer-date:{first.isoformat()}..{last.isoformat()}")
        months.append({"month": first.strftime("%b %y"), "count": count})

    year_start = today - dt.timedelta(days=364)
    commits_year = search_count(f"author:{USER} committer-date:{year_start.isoformat()}..{today.isoformat()}")
    metrics = [
        ("Public repos", str(len(repos))),
        ("Stars", str(stars)),
        ("Forks", str(forks)),
        ("Languages", str(len(languages))),
        ("Commits · 12 months", "n/a" if commits_year is None else str(commits_year)),
    ]

    p = svg_start(900, 142, "GitHub account metrics")
    p.append('<text x="24" y="30" class="title">PUBLIC GITHUB SNAPSHOT</text>')
    cell_w = 852 / len(metrics)
    for i, (label, value) in enumerate(metrics):
        x = 24 + i * cell_w
        p.append(f'<text x="{x:.1f}" y="78" class="value" font-size="26">{html.escape(value)}</text>')
        p.append(f'<text x="{x:.1f}" y="104" class="label">{html.escape(label)}</text>')
    p.append(f'<text x="24" y="128" class="muted" font-size="10">Updated {today.isoformat()} · owned, public, non-fork, non-archived repositories</text>')
    write_svg("metrics.svg", p)

    total = sum(languages.values())
    p = svg_start(900, max(120, 62 + min(10, len(languages)) * 29), "Programming language distribution")
    p.append('<text x="24" y="30" class="title">LANGUAGES · SHARE OF CODE BY BYTES</text>')
    palette = ["#60a5fa", "#34d399", "#fbbf24", "#f472b6", "#a78bfa", "#fb923c", "#22d3ee", "#f87171", "#a3e635", "#c084fc"]
    for i, (lang, size) in enumerate(languages.most_common(10)):
        y = 60 + i * 29
        pct = size * 100 / total if total else 0
        color = palette[i % len(palette)]
        label = html.escape(lang)
        p.append(f'<text x="24" y="{y}" fill="#e5e7eb" font-size="13">{label}</text>')
        p.append(f'<rect x="190" y="{y-12}" width="500" height="10" rx="5" fill="#374151"/>')
        p.append(f'<rect x="190" y="{y-12}" width="{500*pct/100:.2f}" height="10" rx="5" fill="{color}"/>')
        p.append(f'<text x="720" y="{y}" fill="#e5e7eb" font-size="12">{pct:.1f}%</text>')
        p.append(f'<text x="790" y="{y}" class="muted" font-size="11">{size/1024:.0f} KB</text>')
    if not languages:
        p.append('<text x="24" y="70" class="muted" font-size="13">No language statistics available.</text>')
    p.append(f'<text x="24" y="{max(110, 75 + min(10, len(languages))*29)}" class="muted" font-size="10">Aggregated across {len(repos)} repositories · Top 10 shown · generated {today.isoformat()}</text>')
    write_svg("languages.svg", p)

    p = svg_start(900, 190, "Monthly commit activity")
    p.append('<text x="24" y="30" class="title">COMMIT ACTIVITY · LAST 12 MONTHS</text>')
    known = [m["count"] for m in months if m["count"] is not None]
    max_count = max(known, default=1) or 1
    chart_x, chart_y, chart_h, bar_w, gap = 30, 58, 92, 42, 27
    for i, item in enumerate(months):
        x = chart_x + i * (bar_w + gap)
        count = item["count"]
        h = 0 if count is None else max(2, chart_h * count / max_count)
        fill = "#60a5fa" if count is not None else "#4b5563"
        p.append(f'<rect x="{x}" y="{chart_y + chart_h - h:.1f}" width="{bar_w}" height="{h:.1f}" rx="5" fill="{fill}"/>')
        shown = "—" if count is None else str(count)
        p.append(f'<text x="{x+bar_w/2}" y="{chart_y+chart_h-h-6:.1f}" text-anchor="middle" fill="#e5e7eb" font-size="10">{shown}</text>')
        p.append(f'<text x="{x+bar_w/2}" y="170" text-anchor="middle" class="label">{html.escape(item["month"])}</text>')
    p.append('<text x="24" y="186" class="muted" font-size="9">Counts use GitHub commit search by author; unavailable months are shown as dashes. Search results may be subject to GitHub indexing.</text>')
    write_svg("activity.svg", p)

    print(f"Generated metrics for {len(repos)} repositories; {len(languages)} languages.")
    print("Monthly commits:", months)

if __name__ == "__main__":
    main()

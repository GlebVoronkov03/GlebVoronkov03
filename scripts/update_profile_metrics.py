#!/usr/bin/env python3
"""Generate profile metrics and technology charts from public GitHub repositories."""
import datetime as dt
import html
import json
import os
import urllib.parse
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

USER = os.environ.get("GITHUB_REPOSITORY_OWNER", "GlebVoronkov03")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
OUT = Path("assets/generated")
OUT.mkdir(parents=True, exist_ok=True)
HEADERS = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "github-profile-metrics",
}
if TOKEN:
    HEADERS["Authorization"] = f"Bearer {TOKEN}"

TECH_MARKERS = {
    "PyTorch": ["torch"],
    "TensorFlow": ["tensorflow"],
    "LangChain": ["langchain"],
    "LangGraph": ["langgraph"],
    "FastAPI": ["fastapi"],
    "Streamlit": ["streamlit"],
    "Open3D": ["open3d"],
    "Trimesh": ["trimesh"],
    "NumPy": ["numpy"],
    "SciPy": ["scipy"],
    "ChromaDB": ["chromadb", "chroma-hnswlib"],
    "Ollama": ["ollama"],
    "OpenCV": ["opencv-python", "opencv"],
    "PyQt": ["pyqt6", "pyqt5", "pyside6"],
    "React": ['"react"'],
    "Vite": ['"vite"'],
    "CUDA": ["cuda"],
    "CMake": ["cmakelists.txt"],
    "Docker": ["dockerfile", "docker-compose"],
}
ICON_SLUGS = {
    "Python": "python", "C": "c", "C++": "cplusplus", "C#": "csharp",
    "Java": "java", "JavaScript": "javascript", "TypeScript": "typescript",
    "Go": "go", "Rust": "rust", "Ruby": "ruby", "PHP": "php",
    "Swift": "swift", "Kotlin": "kotlin", "Dart": "dart",
    "HTML": "html5", "CSS": "css3", "Shell": "bash", "CMake": "cmake",
    "Dockerfile": "docker", "Jupyter Notebook": "jupyter",
}

def request_json(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.load(response)

def request_text(url):
    req = urllib.request.Request(url, headers={"User-Agent": "github-profile-metrics"})
    with urllib.request.urlopen(req, timeout=20) as response:
        return response.read(500_000).decode("utf-8", errors="replace")

def get_repositories():
    result = []
    for page in range(1, 4):
        batch = request_json(
            f"https://api.github.com/users/{USER}/repos?type=owner&per_page=100&page={page}"
        )
        if not batch:
            break
        result.extend(
            repo for repo in batch
            if not repo.get("private") and not repo.get("fork") and not repo.get("archived")
        )
        if len(batch) < 100:
            break
    return result

def get_languages(repo):
    try:
        return request_json(repo["languages_url"])
    except Exception as exc:
        print(f"Language data unavailable for {repo['full_name']}: {exc}")
        return {}

def scan_repo_technologies(repo):
    """Count technologies only when found in manifests/build files, not README prose."""
    try:
        root = request_json(f"https://api.github.com/repos/{repo['full_name']}/contents")
    except Exception as exc:
        print(f"Cannot inspect {repo['full_name']}: {exc}")
        return set()
    allowed = {
        "requirements.txt", "pyproject.toml", "setup.py", "setup.cfg",
        "package.json", "cargo.toml", "go.mod", "cmakelists.txt",
        "dockerfile", "docker-compose.yml", "docker-compose.yaml",
        "environment.yml", "environment.yaml",
    }
    texts = []
    for item in root if isinstance(root, list) else []:
        if item.get("type") == "file" and item.get("name", "").lower() in allowed:
            try:
                texts.append(item.get("name", "").lower())
                if item.get("download_url"):
                    texts.append(request_text(item["download_url"]).lower())
            except Exception as exc:
                print(f"Cannot read manifest in {repo['full_name']}: {exc}")
    haystack = "\n".join(texts)
    detected = set()
    for technology, markers in TECH_MARKERS.items():
        if any(marker in haystack for marker in markers):
            detected.add(technology)
    return detected

def search_total(query):
    url = "https://api.github.com/search/commits?" + urllib.parse.urlencode(
        {"q": query, "per_page": 1}
    )
    try:
        return int(request_json(url).get("total_count", 0))
    except Exception as exc:
        print(f"Commit search unavailable for {query}: {exc}")
        return None

def search_issue_total(query):
    url = "https://api.github.com/search/issues?" + urllib.parse.urlencode(
        {"q": query, "per_page": 1}
    )
    try:
        return int(request_json(url).get("total_count", 0))
    except Exception as exc:
        print(f"Issue search unavailable for {query}: {exc}")
        return None

def svg_base(width, height, label):
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{html.escape(label)}">',
        '<style>text{font-family:Inter,-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif}.muted{fill:#9ca3af}.value{fill:#f3f4f6;font-weight:700}.label{fill:#a1a1aa;font-size:12px}.title{fill:#f9fafb;font-size:16px;font-weight:700}</style>',
        '<rect width="100%" height="100%" rx="14" fill="#111827" stroke="#374151"/>',
    ]

def save_svg(filename, parts):
    parts.append("</svg>")
    (OUT / filename).write_text("\n".join(parts), encoding="utf-8")

def month_start(today, months_ago):
    index = today.year * 12 + today.month - 1 - months_ago
    year, month_zero = divmod(index, 12)
    return dt.date(year, month_zero + 1, 1)

def draw_metrics(repos, languages, today, commits_year, followers, open_issues, open_prs):
    stars = sum(repo.get("stargazers_count", 0) for repo in repos)
    forks = sum(repo.get("forks_count", 0) for repo in repos)
    metrics = [
        ("Public repos", str(len(repos))),
        ("Stars", str(stars)),
        ("Forks", str(forks)),
        ("Followers", str(followers)),
        ("Languages", str(len(languages))),
        ("Commits · 12 mo", "n/a" if commits_year is None else str(commits_year)),
        ("Open issues*", "n/a" if open_issues is None else str(open_issues)),
        ("Open PRs*", "n/a" if open_prs is None else str(open_prs)),
    ]
    p = svg_base(1000, 158, "GitHub account metrics")
    p.append('<text x="24" y="30" class="title">PUBLIC GITHUB SNAPSHOT</text>')
    cell_width = 952 / len(metrics)
    for index, (label, value) in enumerate(metrics):
        x = 24 + index * cell_width
        p.append(f'<text x="{x:.1f}" y="82" class="value" font-size="23">{html.escape(value)}</text>')
        p.append(f'<text x="{x:.1f}" y="106" class="label">{html.escape(label)}</text>')
    p.append(f'<text x="24" y="139" class="muted" font-size="10">Updated {today.isoformat()} · owned public non-fork repositories · *issues/PRs authored by this account</text>')
    save_svg("metrics.svg", p)

def draw_languages(languages, today, repo_count):
    total = sum(languages.values())
    top = languages.most_common(10)
    height = 88 + max(1, len(top)) * 30
    p = svg_base(1000, height, "Programming language distribution by code bytes")
    p.append('<text x="24" y="30" class="title">LANGUAGES · SHARE OF CODE BYTES</text>')
    palette = ["#60a5fa", "#34d399", "#fbbf24", "#f472b6", "#a78bfa", "#fb923c", "#22d3ee", "#f87171", "#a3e635", "#c084fc"]
    for index, (language, size) in enumerate(top):
        y = 64 + index * 30
        percent = size * 100 / total if total else 0
        color = palette[index % len(palette)]
        icon = ICON_SLUGS.get(language)
        if icon:
            url = f"https://cdn.jsdelivr.net/gh/devicons/devicon/icons/{icon}/{icon}-original.svg"
            p.append(f'<image href="{url}" x="24" y="{y-17}" width="19" height="19"/>')
        else:
            initials = html.escape("".join(word[0] for word in language.split()[:2]).upper()[:2])
            p.append(f'<circle cx="33" cy="{y-7}" r="10" fill="{color}"/><text x="33" y="{y-3}" text-anchor="middle" fill="#111827" font-size="9" font-weight="700">{initials}</text>')
        p.append(f'<text x="55" y="{y}" fill="#e5e7eb" font-size="13">{html.escape(language)}</text>')
        p.append(f'<rect x="230" y="{y-12}" width="500" height="10" rx="5" fill="#374151"/>')
        p.append(f'<rect x="230" y="{y-12}" width="{500*percent/100:.2f}" height="10" rx="5" fill="{color}"/>')
        p.append(f'<text x="755" y="{y}" fill="#e5e7eb" font-size="12">{percent:.1f}%</text>')
        p.append(f'<text x="835" y="{y}" class="muted" font-size="11">{size/1024:.0f} KB</text>')
    if not top:
        p.append('<text x="24" y="70" class="muted" font-size="13">No language statistics available.</text>')
    p.append(f'<text x="24" y="{height-10}" class="muted" font-size="10">Aggregated across {repo_count} owned public non-fork repositories · Top 10 · {today.isoformat()}</text>')
    save_svg("languages.svg", p)

def draw_technologies(technology_counts, repo_count, today):
    top = sorted(technology_counts.items(), key=lambda item: (-item[1], item[0]))[:10]
    height = 88 + max(1, len(top)) * 30
    p = svg_base(1000, height, "Detected frameworks and technologies by repository share")
    p.append('<text x="24" y="30" class="title">FRAMEWORKS & LIBRARIES · SHARE OF REPOSITORIES</text>')
    palette = ["#60a5fa", "#34d399", "#fbbf24", "#f472b6", "#a78bfa", "#fb923c", "#22d3ee", "#f87171", "#a3e635", "#c084fc"]
    for index, (technology, count) in enumerate(top):
        y = 64 + index * 30
        percent = count * 100 / repo_count if repo_count else 0
        color = palette[index % len(palette)]
        initials = html.escape("".join(word[0] for word in technology.split()[:2]).upper()[:2])
        p.append(f'<circle cx="33" cy="{y-7}" r="10" fill="{color}"/><text x="33" y="{y-3}" text-anchor="middle" fill="#111827" font-size="9" font-weight="700">{initials}</text>')
        p.append(f'<text x="55" y="{y}" fill="#e5e7eb" font-size="13">{html.escape(technology)}</text>')
        p.append(f'<rect x="230" y="{y-12}" width="500" height="10" rx="5" fill="#374151"/>')
        p.append(f'<rect x="230" y="{y-12}" width="{500*percent/100:.2f}" height="10" rx="5" fill="{color}"/>')
        p.append(f'<text x="755" y="{y}" fill="#e5e7eb" font-size="12">{percent:.1f}%</text>')
        p.append(f'<text x="835" y="{y}" class="muted" font-size="11">{count}/{repo_count} repos</text>')
    if not top:
        p.append('<text x="24" y="70" class="muted" font-size="13">No supported dependency manifests were found.</text>')
    p.append(f'<text x="24" y="{height-10}" class="muted" font-size="10">Detected in dependency/build manifests only · {today.isoformat()}</text>')
    save_svg("technologies.svg", p)

def draw_activity(today):
    months = []
    for offset in range(11, -1, -1):
        first = month_start(today, offset)
        if first.month == 12:
            next_month = dt.date(first.year + 1, 1, 1)
        else:
            next_month = dt.date(first.year, first.month + 1, 1)
        last = next_month - dt.timedelta(days=1)
        count = search_total(f"author:{USER} committer-date:{first.isoformat()}..{last.isoformat()}")
        months.append({"month": first.strftime("%b %y"), "count": count})
    known = [item["count"] for item in months if item["count"] is not None]
    maximum = max(known, default=1) or 1
    p = svg_base(1000, 196, "Monthly commit activity for the last 12 months")
    p.append('<text x="24" y="30" class="title">COMMIT ACTIVITY · LAST 12 MONTHS</text>')
    chart_x, chart_y, chart_height, bar_width, gap = 30, 58, 92, 48, 30
    for index, item in enumerate(months):
        x = chart_x + index * (bar_width + gap)
        count = item["count"]
        bar_height = 0 if count is None else max(2, chart_height * count / maximum)
        fill = "#60a5fa" if count is not None else "#4b5563"
        p.append(f'<rect x="{x}" y="{chart_y + chart_height - bar_height:.1f}" width="{bar_width}" height="{bar_height:.1f}" rx="5" fill="{fill}"/>')
        shown = "—" if count is None else str(count)
        p.append(f'<text x="{x+bar_width/2}" y="{chart_y+chart_height-bar_height-6:.1f}" text-anchor="middle" fill="#e5e7eb" font-size="10">{shown}</text>')
        p.append(f'<text x="{x+bar_width/2}" y="170" text-anchor="middle" class="label">{html.escape(item["month"])}</text>')
    p.append('<text x="24" y="188" class="muted" font-size="9">GitHub commit search by author and committer date; search indexing may affect counts.</text>')
    save_svg("activity.svg", p)

def draw_top_repositories(repos, today):
    top = sorted(repos, key=lambda repo: (repo.get("stargazers_count", 0), repo.get("forks_count", 0)), reverse=True)[:8]
    p = svg_base(1000, 88 + max(1, len(top)) * 28, "Top public repositories by stars")
    p.append('<text x="24" y="30" class="title">MOST STARRED PUBLIC REPOSITORIES</text>')
    for index, repo in enumerate(top):
        y = 62 + index * 28
        name = html.escape(repo["name"])
        description = html.escape((repo.get("description") or "")[:72])
        p.append(f'<text x="24" y="{y}" fill="#93c5fd" font-size="13" font-weight="700">{name}</text>')
        p.append(f'<text x="310" y="{y}" fill="#d1d5db" font-size="11">{description}</text>')
        p.append(f'<text x="920" y="{y}" text-anchor="end" fill="#fbbf24" font-size="12">★ {repo.get("stargazers_count", 0)}</text>')
    if not top:
        p.append('<text x="24" y="70" class="muted" font-size="13">No public repositories found.</text>')
    p.append(f'<text x="24" y="{80 + len(top)*28}" class="muted" font-size="10">Sorted by stars · {today.isoformat()}</text>')
    save_svg("top-repos.svg", p)

def main():
    today = dt.datetime.now(dt.timezone.utc).date()
    repos = get_repositories()
    languages = Counter()
    for repo in repos:
        languages.update({name: int(size) for name, size in get_languages(repo).items()})

    with ThreadPoolExecutor(max_workers=5) as pool:
        detected = list(pool.map(scan_repo_technologies, repos))
    tech_counts = Counter(technology for found in detected for technology in found)

    profile = request_json(f"https://api.github.com/users/{USER}")
    year_start = today - dt.timedelta(days=364)
    commits_year = search_total(f"author:{USER} committer-date:{year_start.isoformat()}..{today.isoformat()}")
    open_issues = search_issue_total(f"author:{USER} is:open is:issue")
    open_prs = search_issue_total(f"author:{USER} is:open is:pr")

    draw_metrics(repos, languages, today, commits_year, profile.get("followers", 0), open_issues, open_prs)
    draw_languages(languages, today, len(repos))
    draw_technologies(tech_counts, len(repos), today)
    draw_activity(today)
    draw_top_repositories(repos, today)
    print(f"Generated profile metrics for {len(repos)} repositories and {len(languages)} languages.")

if __name__ == "__main__":
    main()

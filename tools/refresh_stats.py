"""Rebuild the local stats with Python 3 and an authenticated GitHub CLI (gh)."""

import json
import re
import subprocess
import urllib.request
from pathlib import Path
from xml.etree import ElementTree

USER = "sedyh"
URL = f"https://github-readme-stats-sedyh.vercel.app/api?username={USER}&include_all_commits=true"
ROWS = 2
OUT = Path(__file__).resolve().parents[1] / "assets"
ICONS = (
    "M8 1.2 10.1 5.5 15 6.1 11.5 9.5 12.35 14.4 8 12.05 3.65 14.4 4.5 9.5 1 6.1 5.9 5.5Z",
    "M1 8H4M12 8H15M12 8A4 4 0 1 1 4 8A4 4 0 0 1 12 8Z",
    "M3 5V11M5 3A2 2 0 1 1 1 3A2 2 0 1 1 5 3ZM5 13A2 2 0 1 1 1 13A2 2 0 1 1 5 13ZM9 3H11Q13 3 13 5V11M11 1 9 3 11 5M15 13A2 2 0 1 1 11 13A2 2 0 1 1 15 13Z",
    "M15 8A7 7 0 1 1 1 8A7 7 0 1 1 15 8ZM9 8A1 1 0 1 1 7 8A1 1 0 1 1 9 8Z",
    "M3 12V3Q3 1 5 1H13V11H5Q3 11 3 13Q3 15 5 15H13V11M6 4V8",
    "M4 1H12V5Q12 10 8 10Q4 10 4 5ZM4 3H1Q1 8 5 8M12 3H15Q15 8 11 8M8 10V14M5 15H11",
)


# Query the same yearly windows as the contribution graph. Count public
# contributions, but only include other people's repositories in "Repos".
CONTRIBUTIONS = """
    commits: commitContributionsByRepository(maxRepositories: 100) {
        repository { ...Repo } contributions { totalCount }
    }
    issues: issueContributionsByRepository(maxRepositories: 100) {
        repository { ...Repo } contributions { totalCount }
    }
    prs: pullRequestContributionsByRepository(maxRepositories: 100) {
        repository { ...Repo } contributions { totalCount }
    }
    commitCount: totalRepositoriesWithContributedCommits
    issueCount: totalRepositoriesWithContributedIssues
    prCount: totalRepositoriesWithContributedPullRequests
"""
REPO_FIELDS = "fragment Repo on Repository { id visibility owner { id } }"


def github_user(fields, fragment=""):
    query = "query($login:String!){user(login:$login){" + fields + "}}" + fragment
    reply = subprocess.run(
        ["gh", "api", "graphql", "-f", f"query={query}", "-f", f"login={USER}"],
        check=True, capture_output=True, timeout=40, text=True,
    )
    result = json.loads(reply.stdout)
    if result.get("errors") or not result.get("data", {}).get("user"):
        raise ValueError("Incomplete GitHub response. Keeping the last successful snapshot.")
    return result["data"]["user"]


def public_activity():
    account = github_user("id contributionsCollection { contributionYears }")
    years = account["contributionsCollection"]["contributionYears"]
    totals = {"commits": 0, "issues": 0, "prs": 0}
    repositories = set()
    for start in range(0, len(years), 4):
        windows = years[start:start + 4]
        query = "".join(
            f'y{year}:contributionsCollection(from:"{year}-01-01T00:00:00Z",'
            f'to:"{year}-12-31T23:59:59Z"){{{CONTRIBUTIONS}}}'
            for year in windows
        )
        data = github_user(query, REPO_FIELDS)
        for year in windows:
            window = data[f"y{year}"]
            for key, total in (("commits", "commitCount"), ("issues", "issueCount"), ("prs", "prCount")):
                if len(window[key]) != window[total]:
                    raise ValueError(f"Incomplete repository list for {year}. Keeping the previous snapshot.")
                for entry in window[key]:
                    repo = entry["repository"]
                    if repo["visibility"] != "PUBLIC":
                        continue
                    totals[key] += entry["contributions"]["totalCount"]
                    if repo["owner"]["id"] != account["id"]:
                        repositories.add(repo["id"])
    return totals, len(repositories)


def stars_and_rank(raw):
    root = ElementTree.fromstring(raw)
    # Keep the existing provider's stars and rank. Its commit search and the
    # public contribution graph cover different sets of commits.
    field = root.find(".//*[@data-testid='stars']")
    stars = (field.text or "").strip() if field is not None else ""
    title = root.findtext("{*}title", "")
    rank = re.search(r"Rank: ([A-Z][+-]?)\s*$", title)
    if not rank or not re.fullmatch(r"\d[\d,.]{0,5}[kKmM]?", stars):
        raise ValueError("Invalid stars or rank. Keeping the last successful snapshot.")
    if not any((text or "").strip() == "Total Commits:" for text in root.itertext()):
        raise ValueError("Expected the lifetime stats card. Keeping the last successful snapshot.")
    return stars, rank[1]


def render(metrics, theme, row):
    ink, muted, accent, gold = {
        "dark": ("#edf4fa", "#a9b5c4", "#91d6d6", "#f0ca82"),
        "light": ("#182b37", "#4b5a68", "#096e77", "#956112"),
    }[theme]
    start = row * 3
    cells = metrics[start:start+3]
    title = ", ".join(f"{label} {number}" for number, label in cells)
    if row == 1:
        title = (f"{cells[0][0]} issues, contributions to {cells[1][0]} other public repositories, "
                 f"rank {cells[2][0]}")
    height = 86 if ROWS == 1 else 62
    body = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="370" height="{height}" '
        f'viewBox="0 {(62 - height) // 2} 370 {height}" role="img">',
        f'<title>{title}</title>',
        '<g font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Helvetica, Arial, sans-serif">',
    ]
    for i, (number, label) in enumerate(cells, start):
        x = 62 + 123 * (i % 3)
        color = gold if i in (0, 5) else accent
        # Fix the advance of the value in SVG, so the pair stays centered
        # on the caption even when a different system font is used.
        width = sum(5.5 if c in ".," else 12 if c.isupper() or c in "+-" else 11 for c in number)
        icon = 12 if i == 4 else 16
        # Compensate for whitespace to the right of the final glyph.
        bearing = {"1": 1, "+": 0.5, "-": 0.5, "k": 0}.get(number[-1], 0.25)
        left = x - (icon + 6 + width) / 2 + bearing
        icon_x = left + icon / 2 - 8
        value_x = left + icon + 6 + width / 2
        body += [
            f'<path transform="translate({icon_x:g} 11)" fill="none" stroke="{color}" stroke-width="1.55" '
            f'stroke-linejoin="round" stroke-linecap="round" d="{ICONS[i]}"/>',
            f'<text x="{value_x:g}" y="26" text-anchor="middle" fill="{ink}" font-size="19" font-weight="650" '
            f'textLength="{width:g}" lengthAdjust="spacingAndGlyphs">{number}</text>',
            f'<text x="{x}" text-anchor="middle" y="46" fill="{muted}" font-size="13">{label}</text>',
        ]
    return "\n".join(body + ["</g></svg>", ""])


def refresh():
    with urllib.request.urlopen(URL, timeout=40) as response:
        stars, rank = stars_and_rank(response.read(100_000))
    totals, repos = public_activity()
    metrics = [
        (stars, "Stars"), (str(totals["commits"]), "Commits"), (str(totals["prs"]), "Pull requests"),
        (str(totals["issues"]), "Issues"), (str(repos), "Repos"), (rank, "Rank"),
    ]
    for theme in ("light", "dark"):
        for row in range(ROWS):
            dest = OUT / f"stats-{row+1}-{theme}.svg"
            dest.write_text(render(metrics, theme, row), encoding="utf-8")


if __name__ == "__main__":
    refresh()

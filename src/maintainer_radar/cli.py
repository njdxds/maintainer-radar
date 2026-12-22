"""Audit the maintenance health of a public GitHub repository.

maintainer-radar checks the signals that tell contributors and users whether
a project is actively and safely maintained: community files (README,
license, contributing guide, code of conduct, security policy), CI
workflows, release and push recency, and basic repository state. It prints a
0-100 score with an explanation for every check, as text, Markdown, or JSON.

Only the Python standard library is used. A GITHUB_TOKEN environment variable
is optional and only raises the GitHub API rate limit.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone

API_BASE = "https://api.github.com"
USER_AGENT = "maintainer-radar/0.1.0"


class RadarError(Exception):
    """A user-facing error (bad input, missing repo, rate limit, ...)."""


@dataclass
class Check:
    name: str
    points: int
    max_points: int
    detail: str

    @property
    def passed(self) -> bool:
        return self.points == self.max_points


@dataclass
class Report:
    repo: str
    url: str
    description: str | None
    stars: int
    forks: int
    open_issues: int
    checks: list[Check] = field(default_factory=list)

    @property
    def score(self) -> int:
        return sum(c.points for c in self.checks)

    @property
    def max_score(self) -> int:
        return sum(c.max_points for c in self.checks)

    @property
    def grade(self) -> str:
        pct = self.score / self.max_score if self.max_score else 0
        for threshold, letter in ((0.9, "A"), (0.75, "B"), (0.6, "C"), (0.4, "D")):
            if pct >= threshold:
                return letter
        return "F"


def parse_repo(value: str) -> tuple[str, str]:
    """Accept 'owner/repo', a github.com URL, or an SSH remote."""
    value = value.strip().rstrip("/")
    ssh = re.match(r"git@github\.com:([^/]+)/(.+?)(?:\.git)?$", value)
    if ssh:
        return ssh.group(1), ssh.group(2)
    url = re.match(r"https?://github\.com/([^/]+)/([^/]+?)(?:\.git)?$", value)
    if url:
        return url.group(1), url.group(2)
    plain = re.match(r"^([^/\s]+)/([^/\s]+?)(?:\.git)?$", value)
    if plain:
        return plain.group(1), plain.group(2)
    raise RadarError(f"Cannot parse repository from {value!r}; use owner/repo or a GitHub URL.")


def fetch_json(path: str, token: str | None = None):
    """GET a GitHub API path and return decoded JSON (None on 404)."""
    request = urllib.request.Request(
        API_BASE + path,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": USER_AGENT,
            **({"Authorization": f"Bearer {token}"} if token else {}),
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        if exc.code in (403, 429):
            raise RadarError(
                "GitHub API rate limit reached. Set GITHUB_TOKEN to raise the limit and retry."
            ) from exc
        raise RadarError(f"GitHub API error {exc.code} for {path}.") from exc
    except urllib.error.URLError as exc:
        raise RadarError(f"Network error reaching GitHub: {exc.reason}") from exc


def _days_since(iso_timestamp: str | None, now: datetime) -> int | None:
    if not iso_timestamp:
        return None
    moment = datetime.fromisoformat(iso_timestamp.replace("Z", "+00:00"))
    return max(0, (now - moment).days)


def _recency_check(name: str, days: int | None, max_points: int, missing: str) -> Check:
    if days is None:
        return Check(name, 0, max_points, missing)
    if days <= 30:
        points = max_points
    elif days <= 90:
        points = round(max_points * 0.75)
    elif days <= 180:
        points = round(max_points * 0.5)
    elif days <= 365:
        points = round(max_points * 0.25)
    else:
        points = 0
    return Check(name, points, max_points, f"last activity {days} day(s) ago")


def audit(owner: str, repo: str, fetch=fetch_json, token: str | None = None,
          now: datetime | None = None) -> Report:
    now = now or datetime.now(timezone.utc)
    base = f"/repos/{owner}/{repo}"
    info = fetch(base, token)
    if info is None:
        raise RadarError(f"Repository {owner}/{repo} not found (or it is private).")

    report = Report(
        repo=f"{owner}/{repo}",
        url=info.get("html_url") or f"https://github.com/{owner}/{repo}",
        description=info.get("description"),
        stars=info.get("stargazers_count", 0),
        forks=info.get("forks_count", 0),
        open_issues=info.get("open_issues_count", 0),
    )

    # Community profile covers README / license / contributing / CoC / templates.
    profile = fetch(f"{base}/community/profile", token) or {}
    files = profile.get("files") or {}

    def file_check(name: str, key: str, max_points: int, hint: str) -> Check:
        present = bool(files.get(key))
        return Check(name, max_points if present else 0, max_points,
                     "present" if present else f"missing - {hint}")

    report.checks.append(file_check("README", "readme", 15, "add a README with install and usage"))
    license_info = info.get("license") or {}
    report.checks.append(Check(
        "License", 15 if license_info.get("spdx_id") else 0, 15,
        license_info.get("spdx_id") or "no recognized license - add a LICENSE file"))
    report.checks.append(file_check("Contributing guide", "contributing", 10,
                                    "add CONTRIBUTING.md so new contributors know the workflow"))
    report.checks.append(file_check("Code of conduct", "code_of_conduct", 5,
                                    "add CODE_OF_CONDUCT.md"))
    report.checks.append(file_check("Issue templates", "issue_template", 5,
                                    "add issue templates to improve report quality"))

    security = fetch(f"{base}/contents/SECURITY.md", token) or fetch(
        f"{base}/contents/.github/SECURITY.md", token)
    report.checks.append(Check(
        "Security policy", 10 if security else 0, 10,
        "present" if security else "missing - add SECURITY.md with a disclosure contact"))

    workflows = fetch(f"{base}/actions/workflows", token) or {}
    workflow_count = workflows.get("total_count", 0)
    report.checks.append(Check(
        "CI workflows", 10 if workflow_count else 0, 10,
        f"{workflow_count} workflow(s) configured" if workflow_count
        else "no GitHub Actions workflows - add CI so PRs are verified automatically"))

    report.checks.append(_recency_check(
        "Recent pushes", _days_since(info.get("pushed_at"), now), 15,
        "no push activity recorded"))

    release = fetch(f"{base}/releases/latest", token)
    release_days = _days_since((release or {}).get("published_at"), now)
    report.checks.append(_recency_check(
        "Latest release", release_days, 10, "no published releases yet"))

    archived = bool(info.get("archived") or info.get("disabled"))
    report.checks.append(Check(
        "Repository state", 0 if archived else 5, 5,
        "archived or disabled" if archived else "active (not archived)"))
    return report


def render_text(report: Report) -> str:
    lines = [
        f"{report.repo}  {report.url}",
        report.description or "(no description)",
        f"stars {report.stars} · forks {report.forks} · open issues/PRs {report.open_issues}",
        "",
    ]
    for check in report.checks:
        mark = "ok " if check.passed else ("-- " if check.points == 0 else "~~ ")
        lines.append(f"[{mark}] {check.name:<20} {check.points:>2}/{check.max_points:<2} {check.detail}")
    lines += ["", f"Score: {report.score}/{report.max_score}  Grade: {report.grade}"]
    return "\n".join(lines)


def render_markdown(report: Report) -> str:
    lines = [
        f"## Maintenance health: [{report.repo}]({report.url})",
        "",
        f"**Score: {report.score}/{report.max_score} (grade {report.grade})** · "
        f"{report.stars} stars · {report.forks} forks · {report.open_issues} open issues/PRs",
        "",
        "| Check | Points | Detail |",
        "| --- | ---: | --- |",
    ]
    for check in report.checks:
        lines.append(f"| {check.name} | {check.points}/{check.max_points} | {check.detail} |")
    return "\n".join(lines)


def render_json(report: Report) -> str:
    return json.dumps({
        "repo": report.repo,
        "url": report.url,
        "description": report.description,
        "stars": report.stars,
        "forks": report.forks,
        "open_issues": report.open_issues,
        "score": report.score,
        "max_score": report.max_score,
        "grade": report.grade,
        "checks": [
            {"name": c.name, "points": c.points, "max_points": c.max_points, "detail": c.detail}
            for c in report.checks
        ],
    }, indent=2)


RENDERERS = {"text": render_text, "markdown": render_markdown, "json": render_json}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="maintainer-radar",
        description="Audit the maintenance health of a public GitHub repository.")
    parser.add_argument("repo", help="owner/repo or a github.com URL")
    parser.add_argument("--format", choices=sorted(RENDERERS), default="text")
    parser.add_argument("--fail-under", type=int, default=None, metavar="SCORE",
                        help="exit with status 1 if the score is below SCORE (for CI gates)")
    args = parser.parse_args(argv)

    try:
        owner, repo = parse_repo(args.repo)
        report = audit(owner, repo, token=os.environ.get("GITHUB_TOKEN"))
    except RadarError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    print(RENDERERS[args.format](report))
    if args.fail_under is not None and report.score < args.fail_under:
        print(f"score {report.score} is below --fail-under {args.fail_under}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

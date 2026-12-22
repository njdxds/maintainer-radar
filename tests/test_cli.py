import unittest
from datetime import datetime, timezone

from maintainer_radar.cli import RadarError, audit, parse_repo, render_json, render_markdown

NOW = datetime(2026, 12, 22, tzinfo=timezone.utc)


def fake_fetch(responses):
    def fetch(path, token=None):
        return responses.get(path)
    return fetch


HEALTHY = {
    "/repos/o/r": {
        "html_url": "https://github.com/o/r",
        "description": "demo",
        "stargazers_count": 42,
        "forks_count": 3,
        "open_issues_count": 2,
        "license": {"spdx_id": "MIT"},
        "pushed_at": "2026-12-20T00:00:00Z",
        "archived": False,
        "disabled": False,
    },
    "/repos/o/r/community/profile": {"files": {
        "readme": {"url": "x"}, "contributing": {"url": "x"},
        "code_of_conduct": {"url": "x"}, "issue_template": {"url": "x"},
    }},
    "/repos/o/r/contents/SECURITY.md": {"name": "SECURITY.md"},
    "/repos/o/r/actions/workflows": {"total_count": 2},
    "/repos/o/r/releases/latest": {"published_at": "2026-12-01T00:00:00Z"},
}


class ParseRepoTests(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(parse_repo("owner/repo"), ("owner", "repo"))

    def test_url(self):
        self.assertEqual(parse_repo("https://github.com/owner/repo.git"), ("owner", "repo"))

    def test_ssh(self):
        self.assertEqual(parse_repo("git@github.com:owner/repo.git"), ("owner", "repo"))

    def test_invalid(self):
        with self.assertRaises(RadarError):
            parse_repo("not a repo")


class AuditTests(unittest.TestCase):
    def test_healthy_repo_scores_full_marks(self):
        report = audit("o", "r", fetch=fake_fetch(HEALTHY), now=NOW)
        self.assertEqual(report.score, report.max_score)
        self.assertEqual(report.grade, "A")

    def test_missing_repo_raises(self):
        with self.assertRaises(RadarError):
            audit("o", "nope", fetch=fake_fetch({}), now=NOW)

    def test_bare_repo_scores_low_with_hints(self):
        responses = {"/repos/o/r": {"pushed_at": "2024-01-01T00:00:00Z", "archived": True}}
        report = audit("o", "r", fetch=fake_fetch(responses), now=NOW)
        self.assertLess(report.score, 20)
        self.assertEqual(report.grade, "F")
        details = " ".join(c.detail for c in report.checks)
        self.assertIn("LICENSE", details)
        self.assertIn("SECURITY.md", details)

    def test_renderers_include_score(self):
        report = audit("o", "r", fetch=fake_fetch(HEALTHY), now=NOW)
        self.assertIn('"score": 100', render_json(report))
        self.assertIn("grade A", render_markdown(report))


if __name__ == "__main__":
    unittest.main()

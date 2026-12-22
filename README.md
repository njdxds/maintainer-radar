# maintainer-radar

Audit the maintenance health of a public GitHub repository in one command.

Before you depend on a project — or before you ask others to contribute to
yours — you want to know whether it is actively and safely maintained.
maintainer-radar checks the signals that matter and explains every point:

- Community files: README, license, contributing guide, code of conduct,
  issue templates
- A security policy (`SECURITY.md`) with a disclosure contact
- CI workflows, so pull requests are verified automatically
- Recency of pushes and of the latest release
- Whether the repository is archived or disabled

The result is a 0–100 score with a grade and a concrete hint for every
missing piece. No dependencies: Python 3.10+ standard library only.

## Usage

```bash
pip install .
maintainer-radar owner/repo
maintainer-radar https://github.com/owner/repo --format markdown
maintainer-radar owner/repo --format json
```

Use it as a CI gate for your own project:

```bash
maintainer-radar "$GITHUB_REPOSITORY" --fail-under 80
```

Set `GITHUB_TOKEN` in the environment to raise the GitHub API rate limit
(optional; public repositories work without a token).

## Example output

```text
octocat/Hello-World  https://github.com/octocat/Hello-World
My first repository on GitHub!
stars 3000 · forks 3000 · open issues/PRs 100

[ok ] README                15/15 present
[-- ] License                0/15 no recognized license - add a LICENSE file
...
Score: 45/100  Grade: D
```

## Scoring

| Check | Points |
| --- | ---: |
| README | 15 |
| License | 15 |
| Contributing guide | 10 |
| Code of conduct | 5 |
| Issue templates | 5 |
| Security policy | 10 |
| CI workflows | 10 |
| Recent pushes (decays over a year) | 15 |
| Latest release (decays over a year) | 10 |
| Repository state (not archived) | 5 |

## Development

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

## License

MIT — see [LICENSE](LICENSE).

# Contributing

Thanks for helping improve maintainer-radar.

## Development setup

No dependencies are needed beyond Python 3.10+.

```bash
git clone https://github.com/njdxds/maintainer-radar.git
cd maintainer-radar
PYTHONPATH=src python -m unittest discover -s tests -v
PYTHONPATH=src python -m maintainer_radar owner/repo
```

## Guidelines

- Keep the tool dependency-free (standard library only).
- Every new check needs a unit test with a mocked API response, and a
  scoring-table update in the README.
- Hints must tell the maintainer exactly what to add, not just what is wrong.
- Run the test suite before opening a pull request; CI runs it on
  Python 3.10–3.13.

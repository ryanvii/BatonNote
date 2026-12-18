# Contributing

Use synthetic data and disposable directories for every test. Do not run setup, connect or import against a real workspace as part of development. Avoid including live model transcripts in fixtures, logs or screenshots.

Python 3.10+ and Git are required for tests. Run from a clean checkout.

```sh
python3 -B -m unittest discover -v
python3 -m batonnote demo --json
```

For a packaging check, install build and Ruff in a development environment.

```sh
python3 -m pip install build ruff==0.17.8
ruff check .
ruff format --check .
python3 -m build
python3 scripts/smoke.py dist/*.whl
```

The smoke test builds a disposable virtual environment, installs the wheel offline, replays startup events and checks the handoff loop. Keep only one wheel in the distribution directory for this check.

For a new source adapter include text, role, timezone, unsupported-event and privacy fixtures. For new writes test preview, concurrent updates and failed writes. Keep the default path offline and preserve the distinction between an unreviewed proposal and an applied note.

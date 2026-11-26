# Contributing to Veridex

Thanks for taking a look. Veridex is small on purpose: standard library only, strict validation, and every number reproducible.

## Set up
```bash
python -m venv venv && source venv/bin/activate     # Python 3.11+
pip install -e ".[dev]"
pytest -q && ruff check .
python scripts/mutation_check.py                     # every line must say KILLED
```

## Ground rules
- Add a test with every change. New metrics need a hand-checked value and, where possible, a scikit-learn cross-check.
- If you add a check that should catch a bug, add a mutation for it in `scripts/mutation_check.py`.
- No runtime dependencies without a strong reason. Config and rubrics are TOML.
- Keep results honest: never commit demo or stub numbers as measurements. Real numbers come with dataset size and intervals.
- Never commit API keys; use environment variables. Check provider terms before committing cached model outputs.

## Reporting problems
Open an issue with the command you ran, the full output, and your Python version. For a wrong number, include the smallest
input file that reproduces it.

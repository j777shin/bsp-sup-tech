# Synthetic data generators

- `generate_frp.py`: synthetic FRP returns for 20 fictional banks, written to `data/synthetic/frp`. It builds on `tools/frp_core` for the slice, indicators and signals. See `data/synthetic/frp/README.md` for the method, scenarios and assumptions.
- `test_generate_frp.py`: tests for gold expectations, calendar, amendment scope and determinism. They also fail if the committed fixtures are stale.

```bash
python3 tools/synthetic/generate_frp.py
```

```bash
python3 -m unittest discover -s tools/synthetic
```

Standard library only. The same seed gives byte-identical files under Python 3.9 and 3.13.

Still to come: qualitative documents, prior and draft RAMs, and the supervisory record (S4 review loop and S5 follow-up).

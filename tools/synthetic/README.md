# Synthetic data generators

- `generate_frp.py`: synthetic FRP returns for 20 fictional banks, written to `data/synthetic/frp`. It builds on `tools/frp_core` for the slice, indicators and signals. See `data/synthetic/frp/README.md` for the method, scenarios and assumptions.
- `test_generate_frp.py`: tests for gold expectations, calendar, amendment scope and determinism. They also fail if the committed fixtures are stale.
- `generate_casework.py`: documents with passage ids, prior and draft RAMs, the supervisory record and gold labels for S1 to S5, written to `data/synthetic/casework`. It reads the FRP fixtures, so run it after `generate_frp.py`. See `data/synthetic/casework/README.md`.
- `test_generate_casework.py`: tests for the checks, the RAM shape, each scenario's gold label, fictional names, and stale fixtures.

```bash
python3 tools/synthetic/generate_frp.py
```

```bash
python3 tools/synthetic/generate_casework.py
```

```bash
python3 -m unittest discover -s tools/synthetic
```

Standard library only. The same seed gives byte-identical files under Python 3.9 and 3.13.

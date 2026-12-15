# Core FRP slice tools

- `frp_core.py`: loads the slice spec against the extracted dictionary (`data/schema/frp/frp_accounts.csv`). It evaluates sum rules, checks ties, bounds and signs, and evaluates indicator definitions. The synthetic generator builds on it.
- `build_core_slice.py`: writes `data/schema/frp_core/` and its check report. It exits non-zero if the spec does not resolve or the worked example fails a check.
- `test_frp_core.py`: unit tests.

```bash
python3 tools/frp_core/build_core_slice.py
```

```bash
python3 -m unittest discover -s tools/frp_core
```

Standard library only. Output is byte-identical under Python 3.9 and 3.13. See `data/schema/frp_core/README.md` for conventions and open assumptions.

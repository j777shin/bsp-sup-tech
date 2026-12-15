# RAM rules

- `ram_engine.py`: the RAM rating rules, ported from the main prototype (`app/backend/ram_engine.py`, commit fa6b056), plus an adapter for RAM documents in BSP's Sample RAM JSON 4.0 shape. `calculate_outputs(doc)` recomputes the outputs block (activity and parent aggregates, overall net risk, support with any override, composite) from the recorded ratings. It never writes a rating, and it reports a recorded net risk that differs from the heat map without a reason, and an override without a reason.
- The rules are data: `config/methodology/bsp-ram-interim-v0.1.json` is a byte-for-byte copy of the main prototype's interim, unvalidated reading of BSP's RAM workbook.
- `test_ram_engine.py`: heat map, composite, reasons, override, and a comparison with the Sample RAM JSON when `refs/` is present.

```bash
python3 -m unittest discover -s tools/ram
```

Ratings are integers equal to the methodology scores; 1 is the worst level on every scale, as in the sample. Risk-area ids follow the sample (`market-conduct`, `bank-wide`, `liquidity`, `irrbb`) and are mapped to the methodology's codes.

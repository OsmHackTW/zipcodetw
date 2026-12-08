# AGENTS.md

This file provides guidance to AI coding agents when working with code in this repository.

## What this is

`zipcodetw` is a Python library that finds Taiwan ZIP codes (3+3 format) from a free-form address. The only public API is `zipcodetw.find(addr_str)`, which returns the longest ZIP code prefix it can determine (`'1'` → `'110'` → `'110xxx'`), or `''` when nothing matches.

## Commands

There is no `requirements.txt`, lint config, or test config. The package is Python 3 only (`python_requires = '>=3.13'` in `setup.py`) and has no runtime dependencies; tests need `pytest`, the web demo needs `flask`. `Pipfile` and `Pipfile.lock` are stale: they still pin `six`, `unicodecsv` and Python 3.7.

```bash
# Build the SQLite index (required before zipcodetw.find works from source; ~2s, ~27MB)
python -m zipcodetw.builder                      # writes zipcodetw/2102_01.db (gitignored)
python -m zipcodetw.builder <csv_path> <db_path> # custom paths (positional when clime is not installed)

# Tests (single file, test.py at repo root; does not need the built index)
python -m pytest test.py
python -m pytest test.py::test_rule_match
python -m pytest test.py -k subno

# Web demo (needs flask and the built index)
python web/zipcodetw_server.py

# Benchmark find() against the built index
python scripts/benchmark.py
```

All 18 tests pass under pytest with warnings treated as errors (`python -W error -m pytest test.py -W error`). `.travis.yml` is stale: it runs `nosetests`, installs from a nonexistent `requirements.txt`, and lists Python 2.6 to 3.6.

## Architecture

All logic lives in `zipcodetw/util.py` as three classes; `__init__.py` just wires a module-level `Directory` to the default DB path and exposes its `find`.

**`Address`** — normalizes then tokenizes an address string.
- `normalize` strips whitespace/commas, maps `台`→`臺`, `-`/`~`→`之`, full-width digits to ASCII, and Chinese numerals to digits *only* when followed by a unit char (`段路街巷弄號樓`), so `八德路` is preserved but `三段` becomes `3段`.
- `TOKEN_RE` yields 4-tuples `(no, subno, name, unit)`, indexed by the `NO/SUBNO/NAME/UNIT` constants. A token is either a named part (`('', '', '大安', '區')`) or a numbered part (`('1', '之1', '', '號')`). `flat()` joins tokens back into a string and is what gets used as the DB key.

**`Rule(Address)`** — one row of Chunghwa Post's delivery-range column (e.g. `單  27號至  47號`, `連   2之   4號以上`). `Rule.part` pulls the rule keywords (`單 雙 以上 以下 至 全 含附號 附號全 …`) out into `rule_tokens` and tokenizes the remainder as an address. `match(addr)` requires the leading tokens to equal the address's tokens exactly, then evaluates each rule keyword against the address's `(no, subno)` pair at the next position.

**`Directory`** — the SQLite-backed index, with two tables:
- `precise(addr_str, rule_str, zipcode)`: key is the flattened city+area+road; value is the full rule string to be re-parsed into a `Rule` at query time.
- `gradual(addr_str, zipcode)`: key is every contiguous token sub-sequence of the head address (plus the `(0, 2)` skip pair, so `台北市秀山街` works without the district); value is the *common prefix* of all ZIP codes seen for that key (`get_common_part`). This is what makes partial answers and middle-token lookups like `松山區` possible.

`find` walks from the longest non-numeric prefix of the address down to one token: at each length it tries `precise` rules first, then falls back to `gradual`. There is one special case on the first iteration for addresses whose third token is a `村`/`里`: it drops the `鄰` token and either drops the `村/里` token or strips its unit, then retries `precise`.

`within_a_transaction` opens a new SQLite connection per call unless `keep_alive=True` (the default is per-call for thread safety; tests use `':memory:'` with `keep_alive=True`, which is required for an in-memory DB to survive between calls). A kept-alive connection stays open until `Directory.close()` is called.

### Data and packaging

- Source data is `zipcodetw/2102_01.csv` (Chunghwa Post 3+3 directory, v2102.01; columns `ZIPCODE,CITY,AREA,ROAD,SCOOP`). `load_chp_csv` takes an iterable of text lines (not bytes), skips the header and treats `row[0]` as the ZIP code, `row[-1]` as the rule, and everything between as the head address.
- The `.db` is never committed or shipped in the sdist (`MANIFEST.in` excludes it); `setup.py` overrides the `build_py` command to build it when the package is built (pip installs from a wheel and never runs `install`, so hooking `install` does not work). `setup.py` imports `zipcodetw.builder` at module level, so it must be run from the repo root.
- Updating the data means adding the new CSV, updating the two filenames in `zipcodetw/__init__.py`, and bumping `version` in `setup.py` and the changelog in `README.rst`. `scripts/dbf_tmp.py` is a one-off converter from the post office's DBF dump to CSV.
- `scripts/stat.py` is stale: it reads `_dir.tokens_rzpairs_map` / `tokens_gzipcode_map`, which belonged to the pre-v0.4 in-memory index and no longer exist.

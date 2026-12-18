# AGENTS.md

This file provides guidance to AI coding agents when working with code in this repository.

## What this is

`zipcodetw` is a Python library that finds Taiwan ZIP codes (3+3 format) from a free-form address. The only public API is `zipcodetw.find(addr_str)`, which returns the longest ZIP code prefix it can determine (`'1'` → `'110'` → `'110xxx'`), or `''` when nothing matches.

## Commands

There is no `requirements.txt`, lint config, or test config. The package is Python 3 only (`python_requires = '>=3.13'` in `setup.py`) and has no runtime dependencies; tests need `pytest`, the web demo needs `flask`. `Pipfile` and `Pipfile.lock` are stale: they still pin `six`, `unicodecsv` and Python 3.7.

```bash
# Build the SQLite index (required before zipcodetw.find works from source; ~2s, ~27MB)
python -m zipcodetw.builder                      # writes zipcodetw/2606_01.db (gitignored)
rm zipcodetw/2606_01.db                          # do this first after changing normalize/tokenize: the builder adds to an existing DB, so stale keys would survive
python -m zipcodetw.builder <csv_path> <db_path> # custom paths (positional when clime is not installed)

# Tests (single file, test.py at repo root; does not need the built index)
python -m pytest test.py
python -m pytest test.py::test_rule_match
python -m pytest test.py -k subno

# Web demo (needs flask and the built index)
python web/zipcodetw_server.py

# Benchmark find() against the built index
python scripts/benchmark.py

# Check the settings of Chunghwa Post's API (needs python-dotenv, the chp-api extra)
python scripts/chp_api.py --check
# Ask the post office's API, and compare its ZIP code with zipcodetw's
python scripts/chp_api.py 臺北市大安區金山南路2段2號
```

`scripts/chp_api.py` is a client of Chunghwa Post's Web API (https://nsda.post.gov.tw/Frontend/WebAPIService/): `get_post_addr_no` (`GetPostAddrNo`, by address) and `get_post_addr` (`GetPostAddr`, by address code). As the post office's guide does, it POSTs with every parameter, `APIKey` included, in the query string, and reads `{status, message, result}`; anything but `status == 'OK'` raises `ChpApiError`, whose message never has the key. The key is only for a member and is bound to the registered IP. Its settings (`CHP_API_KEY`; optional `CHP_API_URL`, the base URL shared by both actions (`…/Api/OpenAPI`, the default; the script adds `/GetPostAddrNo` or `/GetPostAddr`), which may also be an action's URL, and `CHP_API_TIMEOUT`) are read from the environment or from `.env` at the repo root (gitignored; `.env.example` lists them); a variable already in the environment wins. It uses only the standard library for HTTP and is a separate script so the library keeps no runtime dependency. Its tests use a fake `urlopen` and never call the API; the `load_config` test is skipped without `python-dotenv`.

All tests pass under pytest with warnings treated as errors (`python -W error -m pytest test.py -W error`). `.travis.yml` is stale: it runs `nosetests`, installs from a nonexistent `requirements.txt`, and lists Python 2.6 to 3.6.

## Architecture

All logic lives in `zipcodetw/util.py` as three classes; `__init__.py` just wires a module-level `Directory` to the default DB path and exposes its `find`.

**`Address`** — normalizes then tokenizes an address string.
- `normalize` strips whitespace/commas, maps variant characters to the form the post office uses (`台`→`臺`; the table is `zipcodetw/variants.csv`, see below), `-`/`~`→`之`, full-width digits to ASCII, and Chinese numerals (up to `九十九`, including multiples of ten such as `十樓`) to digits *only* when followed by a unit char (`段路街巷弄號樓`), so `八德路` is preserved but `三段` becomes `3段`. It then drops any number written before the address, whatever its length (a ZIP code, or a truncated or malformed one such as `8450`, which the source data has) (`116臺北市`→`臺北市`), but not a number followed by `之`, `附` or a unit (`271號`, `1附號`). `tokenize` also turns a basement floor `地下3樓` into `-3樓` (after normalizing, since `normalize` maps `-` to `之` and a rule string is normalized twice), so `parse` gives `(-3, 0)` and `271號地下3樓至2樓` works as a range. `normalize` then drops the `臨` of a temporary house number (`臨1號`, but not the lane `臨1巷`) and moves a sub-number written after `號` to the post office's form (`1號之1`→`1之1號`; `1號之2樓` is left alone). `附N` between a number and `號` is a sub-number, the same as `之N` (`87附1號`→`87之1號`, `64之5附1號`→`64之5之1號`, whose deeper level `TOKEN_RE` drops); the post office writes `87之1號` as `87附1號`. A rule's `附號` has no number and is unchanged.
- `TOKEN_RE` yields 4-tuples `(no, subno, name, unit)`, indexed by the `NO/SUBNO/NAME/UNIT` constants. A token is either a named part (`('', '', '大安', '區')`) or a numbered part (`('1', '之1', '', '號')`). `flat()` joins tokens back into a string and is what gets used as the DB key. A name is the shortest text before a unit char, so a city or district whose name contains one (`前鎮區`, `阿里山鄉`) would be split (`前`+`鎮`); `AREA_NAMES_WITH_UNIT_CHAR` lists them so `TOKEN_RE` keeps each whole, and `test_address_tokenize_every_area_name` fails if the CSV has one that isn't listed. A village whose name contains a unit char (`大里里`, `新市里`) is split here too, and `find` rejoins it (see `rejoin_village`).

**`Rule(Address)`** — one row of Chunghwa Post's delivery-range column (e.g. `單  27號至  47號`, `連   2之   4號以上`). `Rule.part` pulls the rule keywords (`單 雙 以上 以下 至 全 含附號 附號全 …`) out into `rule_tokens` and tokenizes the remainder as an address. `Rule(rule_str, head_addr_str)` extracts keywords only after the head address, so road names such as `十全二路` survive; without a head (or when the rule doesn't start with it) the whole string is scanned. An upper bound with its number omitted (`7之1號至之10號`) is expanded first. A bare `N附號` (`五權路1附號`) is read as `N附號全`: the sub-numbers of `N`, not `N` itself. A floor condition at the end of a rule (`雙 188號至 202號 2樓以上`, `1樓`, `2樓以下`, `地下 1樓至 1樓`) is parted from it first (`part_floor_range`) into `floor_range`, `(low, high)` with `None` for an open end, so it neither ends up in `rule_tokens` nor counts as the rule's numbers. `match(addr, strict=False)` requires the leading tokens (up to `get_last_pos()`) to equal the address's tokens exactly, then evaluates each rule keyword against the address's `(no, subno)` pair at the next position, ignoring that token's unit. An upper bound without a sub-number covers its sub-numbers unless `strict`; so does a rule that is just a number (`156號` covers `156之7號`). `及以上附號` covers only sub-numbers of the same number. A rule with a `floor_range` also requires the address's floor (`Address.get_floor`) to be within it; an address without a floor is on the 1st floor, as it is to the post office (confirmed against its API: `文萊路278號` goes to `276號至286號 1樓`, and `四維街130號`, which has only a `2樓以上` rule, gets just `830`).

**`Directory`** — the SQLite-backed index, with two tables:
- `precise(addr_str, rule_str, zipcode)`: key is the flattened city+area+road; value is the full rule string to be re-parsed into a `Rule` at query time.
  Rules of the same key are read back `order by rowid`, i.e. in CSV order, because overlapping rules are resolved by that order; don't `VACUUM` the DB or turn the table into `WITHOUT ROWID`.
- `gradual(addr_str, zipcode)`: key is every contiguous token sub-sequence of the head address (plus the `(0, 2)` skip pair, so `台北市秀山街` works without the district); value is the *common prefix* of all ZIP codes seen for that key (`get_common_part`). This is what makes partial answers and middle-token lookups like `松山區` possible.

`find` walks from the full token length down to one token: at each length it tries `precise` rules first, then falls back to `gradual`. `start_len` is the longest prefix that doesn't end with a number; lengths above it exist for lane names that end with a number (`鼎金六巷`), and there `gradual` is used only if the key has its own `precise` rules. Among the rules of a key that match, `Rule.match_rank` and `find` pick one in this order: a sub-number covered only by a rule that is just a number (`WITHIN_NO`) is the very last resort, and one covered only by the relaxed upper bound of `以下` comes just before it (`10之1號` goes to `雙10號以下`, not `10號`); then more exactly-matched tokens first; then a rule that names the sub-numbers of the address's number (`118之1號至172號`, `附號全`), even if it comes later in the CSV; then bounded rules before whole-road rules (`全`, `單全`); otherwise CSV order. The upper bound of a `至` range covers its sub-numbers as an ordinary match, so when it overlaps another range (`106之1號` in `100號至106號` and `106號至116號`) the earlier CSV row wins. These orders, `313之1號` going to `單全` rather than `單313號以下`, and `青島東路10之1號` going to `雙10號以下` rather than `10號`, were confirmed against Chunghwa Post's query system. `find` first rejoins a village whose name contains a unit char (`頂街里` is tokenized as `頂街` and `里1鄰`, `大里里` as `大里` and `里…`) right after the district (`rejoin_village`). It relies on the length of the names (issue #6): with its `村`/`里`, a village has 3 to 5 chars, except `東村` and `西村`, so `大里` can't be a village but `仕和里` is one, and the `里` after it belongs to the road (`仕和里里林西路`). (A district has at least 3 chars too, except `東西南北中區`.) `find` then drops every `鄰` token (a number followed by `鄰`, or a village written without its `村`/`里` stuck to it, as in `達卡努瓦3鄰`); the `村`/`里` is kept because some heads contain it (`通南里中山路`). There is one special case at `i == start_len` (computed before any mutation) for addresses whose third token is a `村`/`里` and whose key has no rules: it either drops the `村/里` token or strips its unit, then retries `precise` from the longest key down to three tokens.

Three fallbacks cover roads that aren't in the directory (issues #5 and #6). If a key has rules but none matches and a named part follows it (`仁德路六六東1巷`), `get_named_part_zipcode` returns the common part of the zipcodes of the rules with a rule keyword directly on the key's numbers (so not `60號` or `1附號`, which are about a single number (`Rule.is_of_a_no`), and not `207巷…`), when that is longer than `gradual`. And if the result is still shorter than six digits, `find` retries with a numbered lane name that has no rules of its own turned into the lane without its number (`邱厝北1巷` → `邱厝北巷`; `復興3巷` is left alone because it has rules), keeping the longer result. Last, a number right after a place that has no rules of its own (`玉庫106號`, an old address from before the house numbers were reassigned) is read as within the road named after it (`玉庫路`, `玉庫街`; `get_road_of_place_zipcode`), but only when that road's rules covering more than one number all give one ZIP code: single-number rules (`475號`) are buildings and are skipped, and a place with its own rules (`福星`, next to `福星街`) is left alone, because the post office gives only 3 digits for its uncovered numbers. The main search is `find_tokens`; `find` only drops `鄰` and runs the retries.

`within_a_transaction` opens a new SQLite connection per call unless `keep_alive=True` (the default is per-call for thread safety; tests use `':memory:'` with `keep_alive=True`, which is required for an in-memory DB to survive between calls). A kept-alive connection stays open until `Directory.close()` is called.

### Data and packaging

- Source data is `zipcodetw/2606_01.csv` (Chunghwa Post 3+3 directory, v2606.01; columns `ZIPCODE,CITY,AREA,ROAD,SCOOP`). `load_chp_csv` takes an iterable of text lines (not bytes), skips the header and treats `row[0]` as the ZIP code, `row[-1]` as the rule, and everything between as the head address.
- The `.db` is never committed or shipped in the sdist (`MANIFEST.in` excludes it); `setup.py` overrides the `build_py` command to build it when the package is built (pip installs from a wheel and never runs `install`, so hooking `install` does not work). `setup.py` imports `zipcodetw.builder` at module level, so it must be run from the repo root.
- Updating the data means adding the new CSV, updating the two filenames in `zipcodetw/__init__.py`, and bumping `version` in `setup.py` and the changelog in `README.rst`. `scripts/dbf_tmp.py` is a one-off converter from the post office's DBF dump to CSV.
- `zipcodetw/variants.csv` (columns `variant,standard,note`; `note` is optional) is the variant-character dictionary, loaded once when `zipcodetw.util` is imported by `load_variants_csv`. A variant may be more than one character (`槺榔`→`康榔`); longer variants are replaced first. A missing header, a bad row, a duplicate variant, a variant with a character the normalization already handles (spaces, commas, `-`, `~`, full-width digits, Chinese numerals), or a standard form that itself contains a variant raises `ValueError` at import. Quote a `note` that contains a comma. It is applied to both the CSV and the query, so after editing it delete and rebuild the `.db`.
- `scripts/stat.py` is stale: it reads `_dir.tokens_rzpairs_map` / `tokens_gzipcode_map`, which belonged to the pre-v0.4 in-memory index and no longer exist.

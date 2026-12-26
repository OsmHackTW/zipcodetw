# The ZIP Code Finder for Taiwan

This package lets you find ZIP code by address in Taiwan.

The main features:

1. Fast. It builds ZIP code index by tokenization.
2. Gradual. It returns partial ZIP code rather than nothing when address is not
   detailed enough.
3. Stand-alone. It depends on nothing.

## Usage

Find ZIP code gradually:

```pycon
>>> import zipcodetw
>>> zipcodetw.find('臺北市')
'1'
>>> zipcodetw.find('臺北市信義區')
'110'
>>> zipcodetw.find('臺北市信義區市府路')
'110'
>>> zipcodetw.find('臺北市信義區市府路1號')
'110204'
```

After v0.3, you even can find ZIP code like:

```pycon
>>> zipcodetw.find('松山區')
'105'
>>> zipcodetw.find('秀山街')
''
>>> zipcodetw.find('台北市秀山街')
'100005'
```

## Installation

It is available on PyPI:

```console
$ sudo pip install zipcodetw
```

Just install it and have fun. :)

## Build Index Manually

If you install it by `pip` or `python setup.py install`, a ZIP code index
will be built automatically. But if you want to use it from source code, you
have to build an index manually:

```console
$ python -m zipcodetw.builder
```

## Data

The ZIP code directory is provided by Chunghwa Post, and is available from:
<https://www.post.gov.tw/post/internet/Download/index.jsp?ID=220306>

The rules which the directory lacks, but Chunghwa Post's Web API knows, are in
`zipcodetw/2606_01_supplement.csv`. The directory gives several ZIP codes to
some of its rules; the ones of a range or a whole road are chosen by the API in
`zipcodetw/2606_01_overrides.csv`. See [zipcodetw/README.md](zipcodetw/README.md)
(in Chinese) for how these files work together.

## Notes for macOS

It works on macOS, but there are some things to know:

1. The Python of macOS itself, `/usr/bin/python3`, is too old. It requires
   Python 3.13 or later.
2. If your Python uses the SQLite of macOS (`/usr/lib/libsqlite3.dylib`), calling
   it directly in a forked process after `zipcodetw.find` was called before the
   fork (e.g. `gunicorn --preload`) would crash (`SIGSEGV`). To avoid that crash,
   on macOS a forked child automatically switches a file-backed index to a small
   helper subprocess (and an in-memory index to a pure-Python snapshot taken
   before the fork). Queries in the forked child still work, with a small
   one-time startup overhead when it first reads from disk; non-forked
   processes, threads, and `multiprocessing` with `spawn` (macOS's default) are
   unaffected.

3. Open the web demo, `web/zipcodetw_server.py`, at <http://127.0.0.1:5000>
   rather than `localhost`, which may reach the AirPlay Receiver of macOS on the
   same port and get a 403.

## Changelog

### v0.7.1

1. `zipcodetw.find` is 1.3x to 1.5x faster than v0.7.0 (16x to 35x faster than
   v0.6.5), and the first call after import is 3x to 5x faster by avoiding
   `pathlib` and optimizing `find_tokens`, `rejoin_village`, `RuleSet`, and
   `encode_no`.
2. Compacted the `compiled` table format (storing single plain `全` rules as
   plain ZIP code strings, `±UNBOUNDED` as `null`, and reconstructing match
   orders from `flags`), shrinking `2606_01.db` from 39.4 MB to 26.7 MB and
   cutting cache memory usage by ~38–41%. `Directory` now checks SQLite
   `PRAGMA user_version`, so an index from v0.7.0 must be deleted and built
   again.
3. Building the index (`python -m zipcodetw.builder`) is ~2.9x faster (~1.0s
   instead of ~2.9s) by aggregating `gradual` updates in memory, batching
   SQLite writes, and avoiding redundant tokenization and normalization.
4. Made queries after `os.fork()` safe on macOS even when Python links the
   system `/usr/lib/libsqlite3.dylib`: forked children run file-backed queries
   via a small helper subprocess and read in-memory indexes from a pre-fork
   snapshot.

### v0.7.0

1. Updated to the 3+3 v2606.01 data.
2. Dropped Python 2. It now requires Python 3.13 or later; and
3. depends on nothing again, i.e. `six` and `unicodecsv` were removed.
4. It now builds the ZIP code index while building the package, so the index
   is also there when you install it by modern `pip`.
5. It now handles the multi-level sub-number, e.g. `254之85之11巷`.
6. An upper bound without sub-number now covers its sub-numbers, e.g.
   `484之85號` is within `至484號`, unless another rule claims them.
7. It now handles the upper bound which omits its number, e.g.
   `7之1號至之10號`.
8. It no longer takes the characters in a road name as the rule keywords,
   e.g. `十全二路` and `大連二街`.
9. It now finds the lane whose name ends with a number, e.g. `鼎金六巷`.
10. `及以上附號` now only covers the sub-numbers of the same number, e.g.
    `29號` isn't within `27之13號及以上附號`.
11. The overlapped rules are now matched in the order of the CSV, and the
    rule for the whole road, e.g. `單全`, is the last resort.
12. `二一街` is now `21街` rather than `11街`, so it doesn't collide
    with `十一街` anymore.
13. It now ignores the 鄰 but keeps the 村 or 里 which may be a part of the
    road name, e.g. `通南里5鄰中山路` is found as `通南里中山路`.
14. The variant characters are now maintained in `zipcodetw/variants.csv`,
    and 脚, 舘, 双, 峯, 塩, 鷄 and 竂 were added.
15. Added `Directory.close` for closing the connection.
16. Added `zipcodetw/2606_01_supplement.csv`, the rules which the CSV of
    Chunghwa Post lacks.
17. Added `zipcodetw/2606_01_overrides.csv`, the ZIP codes of the rules
    which the CSV of Chunghwa Post gives several to.
18. `zipcodetw.find` is 10x to 27x faster, i.e. 8 to 20 µs each for many
    different addresses. The rules are now parsed while building the index,
    so an old `.db` has to be deleted and built again. It keeps a read-only
    connection and the areas it has read (up to ~50 MB for the whole
    country), so restart the program after replacing the index.

### v0.6.5

1. Updated to the 3+3 v2102.01 data.
2. Fixed a Python 3 bug, maybe.

### v0.6.2–0.6.4

1. A black hole ate the logs.

### v0.6.1

1. Fixed the py2 py3 compatibility. Thanks the contribution from [Poren Chiang](https://github.com/rschiang) and [Ryan](https://github.com/ryanchentw).

### v0.6

1. Updated the data to 2014/12.

### v0.5.7

1. Fixed a rarely issue that causes IndexError.

### v0.5.6

1. Reverted removing insignificant tokens introduced in v0.5.4.
2. It now handles insignificant tokens; and
3. redundant units in the finding logic (`directory.find`).
4. Allowed number token ends without unit.
5. Now `address.tokens` is a list.

### v0.5.5

1. Fixed a gradual matching issue causing some wrong results.

### v0.5.4

1. Removed the token whose unit is insignificant automatically.

### v0.5.3

1. Fixed and simplified the matching logic for address tail.
2. Refined the index building logic.

### v0.5.2

1. Fixed the issue while it was running in multi-threaded environment.
2. Added a new argument, `keep_alive`, for the `Directory` class.

### v0.5.1

1. Refined the code slightly.

### v0.5

1. It now builds a ZIP code index when you install it; so
2. the package size is 12.5x smaller.
3. The internal API is better now.

### v0.4

1. It now shipped with an index compiled in SQLite; so
2. initiation time is ~680x faster, i.e. ~30ms each import; and
3. `zipcodetw.find` is ~1.9x slower, i.e. ~2ms each call; and
4. has bigger package size.
5. All code was moved into `zipcodetw` package.
6. `zipcodetw.find` now returns unicode instead of string.

### v0.3

1. It builds full index for middle tokens; and
2. also normalizes Chinese numerals now!
3. `zipcodetw.find` is ~1.06x faster.
4. But initiation time increases to ~1.7x.

### v0.2

1. `zipcodetw.find` is 8x faster now!
2. It has a better tokenizing logic; and
3. a better matching logic for sub-number now.
4. `zipcodetw.find_zipcodes` was removed.
5. Internal API was changed a lot.
6. The tests are better now.

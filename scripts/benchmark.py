#!/usr/bin/env python

# Find each address once, so it measures more than the cache.

import random
import sys
from pathlib import Path
from time import perf_counter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

start = perf_counter()
import zipcodetw
end = perf_counter()
print(f'The package took {(end-start)*1000:.1f} ms to load.')

start = perf_counter()
zipcodetw.find('臺北市信義區市府路1號')
end = perf_counter()
print(f'The first find took {(end-start)*1000:.1f} ms.')

def load_real_addrs():
    path = ROOT/'verified_data'/'Kaohsiung.txt'
    return [line.strip() for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]

def load_random_addrs(n=10000):
    '''Any road of the country with any number, so most of the areas and roads
    are read from the index.'''
    import csv
    with open(ROOT/'zipcodetw'/'2606_01.csv', encoding='utf-8', newline='') as f:
        rows = list(csv.reader(f))[1:]
    rnd = random.Random(0)
    return [''.join(row[1:4])+f'{rnd.randint(1, 300)}號' for row in rnd.sample(rows, n)]

for name, addrs in [
    ('real addresses of Kaohsiung', load_real_addrs()),
    ('random addresses of the country', load_random_addrs()),
]:
    addrs = list(dict.fromkeys(addrs))
    random.Random(0).shuffle(addrs)
    start = perf_counter()
    for addr in addrs:
        zipcodetw.find(addr)
    end = perf_counter()
    print(f'{len(addrs):,} {name}: {(end-start)/len(addrs)*1e6:.1f} us each.')

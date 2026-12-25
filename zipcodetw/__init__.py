#!/usr/bin/env python

from os.path import dirname, join
from .util import Directory

# paths
_package_root = dirname(__file__)
_chp_csv_path = join(_package_root, '2606_01.csv')
# the rules which the CSV of Chunghwa Post lacks but its API knows
_supplement_csv_path = join(_package_root, '2606_01_supplement.csv')
# the ZIP codes of the rules which the CSV of Chunghwa Post gives several to
_overrides_csv_path = join(_package_root, '2606_01_overrides.csv')
_db_path = join(_package_root, '2606_01.db')

# make a directory
_dir = Directory(_db_path)

# the API only exposed
find = _dir.find

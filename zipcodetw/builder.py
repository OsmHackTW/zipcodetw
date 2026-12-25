#!/usr/bin/env python

import sys
from . import _chp_csv_path, _db_path, _overrides_csv_path, _supplement_csv_path
from .util import Directory

def build(chp_csv_path=None, db_path=None):

    # use default path if either path is not given.

    # The supplement is only for the default CSV, and goes after it, so the
    # rules of the post office go first. The overrides are only for it, too.

    if chp_csv_path is None:
        csv_paths = [_chp_csv_path, _supplement_csv_path]
        override_csv_paths = [_overrides_csv_path]
    else:
        csv_paths = [chp_csv_path]
        override_csv_paths = []
    if db_path is None:
        db_path = _db_path

    # build the index

    dir_ = Directory(db_path)
    for csv_path in csv_paths:
        with open(csv_path, encoding='utf-8', newline='') as csv_f:
            dir_.load_chp_csv(csv_f)
    for csv_path in override_csv_paths:
        with open(csv_path, encoding='utf-8', newline='') as csv_f:
            dir_.load_override_csv(csv_f)

def build_cmd(chp_csv_path=None, db_path=None):
    '''Build a ZIP code index by the CSV from Chunghwa Post.

    -i, --chp-csv-path  The path of the CSV.
    -o, --db-path       The output path.
    '''

    print('Building ZIP code index ...', end=' ')
    sys.stdout.flush()
    build(chp_csv_path, db_path)
    print('Done.')

if __name__ == '__main__':

    try:
        import clime
    except ImportError:
        build(*sys.argv[1:])
    else:
        clime.start(white_pattern=clime.CMD_SUFFIX)

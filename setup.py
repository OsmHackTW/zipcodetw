#!/usr/bin/env python

import sys
from pathlib import Path

import zipcodetw.builder
from setuptools.command.build_py import build_py

class zipcodetw_build_py(build_py):

    # The index is built here rather than in the install command, because pip
    # installs from a wheel and never runs install.

    def run(self):
        print('Building ZIP code index ... ')
        sys.stdout.flush()
        zipcodetw.builder.build()
        super().run()

from setuptools import setup, find_packages

setup(

    name = 'zipcodetw',
    version = '0.7.1',
    description = 'Find Taiwan ZIP code by address fuzzily.',
    long_description = Path('README.md').read_text(encoding='utf-8'),
    long_description_content_type = 'text/markdown',

    author = 'Mosky',
    url = 'https://github.com/moskytw/zipcodetw',
    author_email = 'mosky.tw@gmail.com',
    license_expression = 'MIT',
    platforms = 'any',
    classifiers = [
        'Development Status :: 5 - Production/Stable',
        'Environment :: Console',
        'Intended Audience :: Developers',
        'Operating System :: OS Independent',
        'Programming Language :: Python',
        'Programming Language :: Python :: 3',
        'Programming Language :: Python :: 3 :: Only',
        'Programming Language :: Python :: 3.13',
        'Programming Language :: Python :: 3.14',
        'Programming Language :: Python :: 3.15',
        'Topic :: Utilities',
        'Topic :: Software Development :: Libraries :: Python Modules',
    ],

    packages = find_packages(),
    python_requires = '>=3.13',
    # the library itself has no dependency
    extras_require = {
        # for scripts/chp_api.py, which reads the settings of the post
        # office's API from .env
        'chp-api': ['python-dotenv'],
        # for web/zipcodetw_server.py
        'web': ['flask'],
        # for test.py, which skips the tests of the two above without them
        'test': ['pytest', 'python-dotenv', 'flask'],
    },
    package_data = {'zipcodetw': ['*.csv', '*.db']},

    cmdclass = {'build_py': zipcodetw_build_py},

)

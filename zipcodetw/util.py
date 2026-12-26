#!/usr/bin/env python

import csv
import json
import os
import re
import sqlite3
import sys
import threading
import weakref
from functools import wraps
from os.path import dirname, join

_variants_csv_path = join(dirname(__file__), 'variants.csv')

# the chars the normalization handles by itself; a variant can't have them
_VARIANT_RESERVED_CHARS = ' 　,，~-０１２３４５６７８９一二三四五六七八九十'

def load_variants_csv(variants_csv_lines):
    '''Load the variant-to-standard maps, e.g., 台 to 臺, from the lines of
    a CSV whose columns are ``variant``, ``standard``, an optional ``note``
    and an optional ``area``.

    It returns a dict of the maps by area. The map of '' is for everywhere,
    and the one of a district, e.g., 岡山區, overrides it there.'''

    rows_iter = csv.reader(variants_csv_lines)

    header = next(rows_iter, None)
    if header is None or header[:2] != ['variant', 'standard']:
        raise ValueError(f'line 1: bad variant header: {header!r}')

    area_variants_map = {'': {}}
    for line_no, row in enumerate(rows_iter, 2):

        if not row:
            continue

        if len(row) not in (2, 3, 4) or not row[0] or not row[1] or row[0] == row[1]:
            raise ValueError(f'line {line_no}: bad variant row: {row!r}')

        variant, standard = row[:2]
        if any(c in _VARIANT_RESERVED_CHARS for c in variant):
            raise ValueError(f'line {line_no}: reserved char in variant: {variant!r}')

        area = row[3] if len(row) == 4 else ''
        if area and area[-1] not in '鄉鎮市區':
            raise ValueError(f'line {line_no}: bad area: {area!r}')

        variant_standard_map = area_variants_map.setdefault(area, {})
        if variant in variant_standard_map:
            raise ValueError(f'line {line_no}: duplicate variant: {variant!r}')

        variant_standard_map[variant] = standard

    everywhere_map = area_variants_map['']
    for area, variant_standard_map in area_variants_map.items():
        for variant, standard in variant_standard_map.items():

            if variant not in everywhere_map:
                raise ValueError(f'{variant!r} of {area} is not a variant of everywhere')

            # a standard form must not be replaced again
            if any(v in standard for v in everywhere_map):
                raise ValueError(f'the standard of {variant!r} has a variant: {standard!r}')

    return area_variants_map

with open(_variants_csv_path, encoding='utf-8-sig', newline='') as _variants_csv_f:
    _area_variants_map = load_variants_csv(_variants_csv_f)

# the map of everywhere, and the ones which override it in an area
_variant_standard_map = _area_variants_map.pop('')

class Address:

    # the cities and districts of the post office whose names contain a unit
    # char, e.g., 前鎮區 or 阿里山鄉; test.py checks that the list is complete
    AREA_NAMES_WITH_UNIT_CHAR = (
        '佳里區', '八里區', '前鎮區', '后里區', '埔里鎮', '大村鄉', '大里區',
        '太麻里鄉', '富里鄉', '左鎮區', '平鎮區', '新市區', '水里鄉', '玉里鎮',
        '番路鄉', '萬里區', '阿里山鄉',
    )

    TOKEN_RE = re.compile(r'''
        (?:
            # a basement floor is negative, e.g., 地下3樓 is -3樓
            (?P<no>-?\d+)
            (?P<subno>之\d+)?
            # the deeper levels of the sub-number are dropped, e.g., 1之2之3號
            (?:之\d+)*
            (?=[巷弄號樓]|$)
            |
            # e.g., 前鎮 of 前鎮區, which isn't 前 and 鎮
            (?P<name>'''+'|'.join(
                re.escape(name[:-1])+'(?='+name[-1]+')'
                for name in AREA_NAMES_WITH_UNIT_CHAR
            )+r'''|.+?)
        )
        (?:
            (?P<unit>[縣市鄉鎮市區村里鄰路街段巷弄號樓])
            |
            (?=-?\d+(?:之\d+)*[巷弄號樓]|$)
        )
    ''', re.X)

    NO    = 0
    SUBNO = 1
    NAME  = 2
    UNIT  = 3

    # The variants of a char go into a char class, which is much faster than an
    # alternative each; the longer variant goes first.
    LONG_VARIANT_RE_STR = ''.join(
        re.escape(variant)+'|'
        for variant in sorted(_variant_standard_map, key=len, reverse=True)
        if len(variant) > 1
    )
    VARIANT_CHARS_RE_STR = ''.join(
        re.escape(variant) for variant in _variant_standard_map if len(variant) == 1
    )

    TO_REPLACE_RE = re.compile(LONG_VARIANT_RE_STR+r'''
        [ 　,，~０-９'''+VARIANT_CHARS_RE_STR+r'''-]
        |
        (?:
            [一二三四五六七八九]?十?[一二三四五六七八九]
            |
            # a multiple of ten, e.g., 十 or 二十
            [一二三四五六七八九]?十
        )
        (?=[段路街巷弄號樓])
    ''', re.X)

    SEPARATOR_RE = re.compile('[ 　,，]')

    # the strs matched but not in here will be removed
    TO_REPLACE_MAP = {
        **_variant_standard_map,
        '-': '之', '~': '之',
        '１': '1', '２': '2', '３': '3', '４': '4', '５': '5',
        '６': '6', '７': '7', '８': '8', '９': '9', '０': '0',
        '一': '1', '二': '2', '三': '3', '四': '4', '五': '5',
        '六': '6', '七': '7', '八': '8', '九': '9',
    }

    # 十 is 10, 十一 is 11, 二十 is 20 and 二十一 is 21
    TO_REPLACE_MAP.update(
        (tens+'十'+ones, str((index_tens or 1)*10+index_ones))
        for index_tens, tens in enumerate(['', *'一二三四五六七八九'])
        for index_ones, ones in enumerate(['', *'一二三四五六七八九'])
    )
    # 二一 is 21
    TO_REPLACE_MAP.update(
        (tens+ones, str(index_tens*10+index_ones))
        for index_tens, tens in enumerate('一二三四五六七八九', 1)
        for index_ones, ones in enumerate('一二三四五六七八九', 1)
    )

    # the variants which an area overrides, e.g., 畓
    AREA_VARIANTS = tuple({
        variant for variants_map in _area_variants_map.values() for variant in variants_map
    })

    # a temporary house number, e.g., 臨1號; a lane like 臨1巷 keeps its 臨
    TEMPORARY_NO_RE = re.compile(r'臨(?=\d+(?:之\d+)*號)')

    # 附N is a sub-number, the same as 之N, e.g., 87附1號 is 87之1號 and
    # 64之5附1號 is 64之5之1號; the 附號 of a rule has no number
    ATTACHED_NO_RE = re.compile(r'(?<=\d)附(?=\d+號)')

    # 1號之1 is written 1之1號 by the post office; 1號之2樓 is left alone
    # because 之2 may be a sub-number or a floor
    SUBNO_AFTER_NO_RE = re.compile(r'(\d+)號((?:之\d+)+)(?![\d樓])')

    # 一 of a section may be written as a dash, e.g., 美村路―段
    DASH_SECTION_RE = re.compile(r'[―—─](?=段)')

    # 0 may be written as a letter, e.g., 45Ｏ巷
    ZERO_LETTER_RE = re.compile(r'(?<=\d)[OＯ]+')

    # 第 before a house number, e.g., 第34號 but not 第31號碼頭, and 之 without
    # a number, e.g., 401之號
    MALFORMED_NO_RE = re.compile(r'第(?=\d+(?:之\d+)*號(?:地下|\d|$))|(?<=\d)之(?=號)')

    # the old address of a county repeated in the new one, e.g.,
    # 小林里8鄰高雄縣甲仙鄉小林村8鄰
    REPEATED_AREA_RE = re.compile(r'(?<=[村里鄰])\D\D縣\D{1,3}?[鄉鎮市](?:\D{1,4}?[村里])?')

    # a number written before the address is dropped, whatever its length,
    # e.g., the ZIP code of 116臺北市 or the truncated one of 8450高雄市; a
    # number of the address, e.g., 271號, isn't one
    LEADING_ZIPCODE_RE = re.compile(r'^\d+(?=[^\d之附段路街巷弄號樓縣市鄉鎮區村里鄰])')

    # a basement floor, e.g., 地下3樓, is the floor -3 (-3樓) after tokenizing
    BASEMENT_FLOOR_RE = re.compile(r'地下(?=\d+樓)')

    # the number after a floor, e.g., 之1 of 4樓之1, which no rule has; 之3 of
    # 2樓之3樓 is another floor
    NO_AFTER_FLOOR_RE = re.compile(r'(?<=\d樓)之(?:\d+(?![\d樓])|[一二三四五六七八九十]+)')

    @staticmethod
    def get_to_replace_map(s):
        '''Get the map for a string which has a variant that an area overrides,
        e.g., 畓 is 隙 in 岡山區, but 沓 elsewhere.'''

        to_replace_map = Address.TO_REPLACE_MAP
        compact_s = Address.SEPARATOR_RE.sub('', s)
        for area, variant_standard_map in _area_variants_map.items():
            if area in compact_s:
                to_replace_map = {**to_replace_map, **variant_standard_map}

        return to_replace_map

    @staticmethod
    def normalize(s):

        if isinstance(s, bytes):
            s = s.decode('utf-8')

        # Most of the addresses need only a few of the replacements, and looking
        # for a char is much faster than a regex which doesn't match.

        to_replace_map = Address.TO_REPLACE_MAP
        for variant in Address.AREA_VARIANTS:
            if variant in s:
                to_replace_map = Address.get_to_replace_map(s)
                break

        if '―' in s or '—' in s or '─' in s:
            s = Address.DASH_SECTION_RE.sub('1', s)
        # the strs which aren't in the map, e.g., a space, are removed
        s = Address.TO_REPLACE_RE.sub(lambda m: to_replace_map.get(m[0], ''), s)
        if 'O' in s or 'Ｏ' in s:
            s = Address.ZERO_LETTER_RE.sub(lambda m: '0'*len(m.group()), s)
        if s[:1].isdecimal():
            s = Address.LEADING_ZIPCODE_RE.sub('', s)
        if '縣' in s[3:]:
            s = Address.REPEATED_AREA_RE.sub('', s)
        if '第' in s or '之號' in s:
            s = Address.MALFORMED_NO_RE.sub('', s)
        if '臨' in s:
            s = Address.TEMPORARY_NO_RE.sub('', s)
        if '附' in s:
            s = Address.ATTACHED_NO_RE.sub('之', s)
        if '號之' in s:
            s = Address.SUBNO_AFTER_NO_RE.sub(r'\1\2號', s)

        return s

    @staticmethod
    def _tokenize_normalized(s):
        if '樓之' in s:
            s = Address.NO_AFTER_FLOOR_RE.sub('', s)
        # The - of a basement floor is added after the normalization, which
        # turns - into 之, so normalizing twice is harmless.
        if '地下' in s:
            s = Address.BASEMENT_FLOOR_RE.sub('-', s)
        return Address.TOKEN_RE.findall(s)

    @staticmethod
    def tokenize(addr_str):
        return Address._tokenize_normalized(Address.normalize(addr_str))

    def __init__(self, addr_str):
        self.tokens = Address.tokenize(addr_str)

    def __len__(self):
        return len(self.tokens)

    def flat(self, sarg=None, *sargs):
        return ''.join(''.join(token) for token in self.tokens[slice(sarg, *sargs)])

    def pick_to_flat(self, *idxs):
        return ''.join(''.join(self.tokens[idx]) for idx in idxs)

    def __repr__(self):
        return f'Address({self.flat()!r})'

    def parse(self, idx):
        try:
            token = self.tokens[idx]
        except IndexError:
            return (0, 0)
        else:
            return parse_no(token)

def parse_no(token):
    '''Get the number and the sub-number of a token.'''
    no, subno = token[0], token[1]
    return (int(no) if no else 0, int(subno[1:]) if subno else 0)

def get_floor(tokens, start_idx):
    '''Get the floor written from the start index on; an address without a floor
    is on the 1st floor, as it is to the post office.'''

    for token in tokens[start_idx:]:
        if token[Address.UNIT] == '樓' and token[Address.NO]:
            return int(token[Address.NO])

    return 1

# A number and its sub-number are encoded as an int, so a range of them is just
# a range of ints. A sub-number which doesn't fit is as good as the largest one.
# The number may be a basement floor, which is negative.
SUBNO_BITS = 20
MAX_SUBNO = (1 << SUBNO_BITS)-1
UNBOUNDED = 1 << 62

def encode_no(no, subno):
    if subno > MAX_SUBNO:
        subno = MAX_SUBNO
    encoded = (no << SUBNO_BITS) | subno
    if encoded > UNBOUNDED:
        return UNBOUNDED
    if encoded < -UNBOUNDED:
        return -UNBOUNDED
    return encoded

class CompiledRule:
    '''A rule which is ready to match, without parsing its string. The index has
    the fields of it as JSON, so they must be plain values.'''

    # the flags
    IS_BARE  = 1 # it has no rule token, e.g., 156號
    IS_WHOLE = 2 # it is just 全
    # it covers the numbers after its tokens, e.g., 單 1號至 9號 or 全, but not
    # 156號 or 1附號, which are about a single number
    IS_RANGE = 4
    NO_BOUND = 8 # it has no bound, e.g., 全 or 單全
    RELAXED_RANK_SHIFT = 4 # bits 4..5 store Rule.get_relaxed_rank() (1..3)

    # what a rule matches as
    CLAIMS_SUBNO, MATCHED, RELAXED = 1, 2, 3

    __slots__ = (
        # the tokens which must be equal are the ones of the address from start
        # to last_pos; the ones before start are already compared
        'start', 'last_pos', 'tokens',
        # 1 or 0 for 單 or 雙, or None
        'parity',
        # the range of the encoded numbers; the relaxed one covers the
        # sub-numbers of an upper bound which has no sub-number
        'low', 'high', 'relaxed_high',
        # the numbers whose sub-numbers it names
        'claimed_nos',
        # (low, high), where None is unbounded, or None
        'floor_range',
        'flags',
        # the orders of the matches, by what it matches as; the lower goes first
        'orders',
        'zipcode',
    )

    def __init__(self, zipcode, parity, low, high, relaxed_high, flags,
                 start, last_pos, tokens=(), claimed_nos=(), floor_range=None):
        self.zipcode = zipcode
        self.parity = parity
        self.low = -UNBOUNDED if low is None else low
        self.high = UNBOUNDED if high is None else high
        self.relaxed_high = UNBOUNDED if relaxed_high is None else relaxed_high
        self.flags = flags
        self.start = start
        self.last_pos = last_pos
        # JSON has no tuple
        self.tokens = [tuple(token) for token in tokens] if tokens else []
        self.claimed_nos = claimed_nos
        self.floor_range = floor_range

        pos_bits = 1023-min(last_pos+1, 1023)
        no_bound = 1 if (flags & CompiledRule.NO_BOUND) else 0
        relaxed_rank = flags >> CompiledRule.RELAXED_RANK_SHIFT
        relaxed_top = relaxed_rank if relaxed_rank > Rule.MATCHED else Rule.MATCHED
        self.orders = (
            0,
            ((Rule.MATCHED << 10 | pos_bits) << 2 | Rule.CLAIMS_SUBNO) << 1 | no_bound,
            ((Rule.MATCHED << 10 | pos_bits) << 2 | Rule.MATCHED) << 1 | no_bound,
            ((relaxed_top << 10 | pos_bits) << 2 | relaxed_rank) << 1 | no_bound,
        )

    def match(self, tokens):
        '''Return what it matches the tokens of an address as, or None. The
        tokens before start aren't compared.'''

        last_pos = self.last_pos
        if last_pos >= len(tokens):
            return None

        is_relaxed = False

        # tokens must be matched exactly

        if self.tokens:
            his_tokens = tokens[self.start:last_pos+1]
            if his_tokens != self.tokens:
                # A number without a rule token, e.g., 156號, covers its
                # sub-numbers, e.g., 156之7號, but only as the last resort.
                my_token, his_token = self.tokens[-1], his_tokens[-1]
                if not (
                    self.flags & CompiledRule.IS_BARE and
                    his_tokens[:-1] == self.tokens[:-1] and
                    my_token[Address.NO] and not my_token[Address.SUBNO] and
                    my_token[Address.UNIT] == '號' == his_token[Address.UNIT] and
                    my_token[Address.NO] == his_token[Address.NO] and
                    his_token[Address.SUBNO]
                ):
                    return None
                is_relaxed = True

        # check the floor condition

        if self.floor_range is not None:
            low, high = self.floor_range
            floor = get_floor(tokens, last_pos+1)
            if (low is not None and floor < low) or (high is not None and floor > high):
                return None

        # check the number

        if last_pos+1 < len(tokens):
            no, subno = parse_no(tokens[last_pos+1])
        else:
            no = subno = 0

        encoded_no = encode_no(no, subno)
        if encoded_no < self.low or encoded_no > self.relaxed_high:
            return None
        if encoded_no == 0 and not self.flags & CompiledRule.IS_BARE:
            return None
        if self.parity is not None and no & 1 != self.parity:
            return None

        if is_relaxed or encoded_no > self.high:
            return CompiledRule.RELAXED

        # The rule which names the sub-numbers of the number goes first, even
        # if it comes later, e.g., 118之1號 is within 118之1號至172號, not
        # 26之65號至118號.
        if subno and no in self.claimed_nos:
            return CompiledRule.CLAIMS_SUBNO

        return CompiledRule.MATCHED

class Rule(Address):

    RULE_TOKEN_RE = re.compile(r'''
        及以上附號|含附號以下|含附號全|含附號
        |
        以下|以上
        |
        # N附號 is the same as N附號全
        附號全?
        |
        [連至單雙全](?=[\d全]|$)
    ''', re.X)

    OMITTED_NO_RE = re.compile(r'(\d+)(之\d+號至)(?=之\d+號)')

    # the floor condition at the end of a rule, after its numbers, e.g.,
    # 雙188號至202號2樓以上, 22巷雙36號以下2樓以下, 56號地下1樓至1樓
    FLOOR_RANGE_RE = re.compile(r'''
        (?<=[號巷弄全上下])
        (?P<low_basement>地下)?(?P<low>\d+)樓
        (?:
            (?P<bound>以上|以下)
            |
            至(?P<high_basement>地下)?(?P<high>\d+)樓
        )?
        $
    ''', re.X)

    @staticmethod
    def part_floor_range(rule_str):
        '''Part the floor condition from the end of a normalized rule, as the
        range of floors, (low, high), where None is unbounded.'''

        m = Rule.FLOOR_RANGE_RE.search(rule_str)
        if not m:
            return (None, rule_str)

        low = int(m.group('low')) * (-1 if m.group('low_basement') else 1)
        if m.group('high'):
            high = int(m.group('high')) * (-1 if m.group('high_basement') else 1)
            floor_range = (low, high)
        elif m.group('bound') == '以上':
            floor_range = (low, None)
        elif m.group('bound') == '以下':
            floor_range = (None, low)
        else:
            floor_range = (low, low)

        return (floor_range, rule_str[:m.start()])

    @staticmethod
    def _part(rule_str, head_addr_str='', head_normalized=False):

        rule_str = Address.normalize(rule_str)

        # The head address is kept as is; it may contain the characters which
        # look like the rule tokens, e.g., 十全二路.
        if head_addr_str:
            if not head_normalized:
                head_addr_str = Address.normalize(head_addr_str)
            if rule_str.startswith(head_addr_str):
                rule_str = rule_str[len(head_addr_str):]
            else:
                head_addr_str = ''

        if rule_str == '全':
            return ({'全'}, None, head_addr_str, '')

        # the number of the upper bound may be omitted, e.g., 7之1號至之10號
        if '號至之' in rule_str:
            rule_str = Rule.OMITTED_NO_RE.sub(r'\1\2\1', rule_str)

        # The floor condition has its own 以上, 以下 or 至.
        if '樓' in rule_str:
            floor_range, rule_str = Rule.part_floor_range(rule_str)
        else:
            floor_range = None

        rule_tokens = set()

        def extract(m):

            token = m.group()
            retval = ''

            if token == '連':
                token = ''
            elif token in ('附號全', '附號'):
                token = '附號全'
                retval = '號'

            if token:
                rule_tokens.add(token)

            return retval

        addr_str = Rule.RULE_TOKEN_RE.sub(extract, rule_str)

        return (rule_tokens, floor_range, head_addr_str, addr_str)

    @staticmethod
    def part(rule_str, head_addr_str=''):
        rule_tokens, floor_range, head_addr_str, addr_str = Rule._part(rule_str, head_addr_str)
        return (rule_tokens, floor_range, head_addr_str+addr_str)

    def __init__(self, rule_str, head_addr_str='', *, head_tokens=None, head_normalized=False):
        self.rule_tokens, self.floor_range, matched_head, tail_addr_str = Rule._part(
            rule_str, head_addr_str, head_normalized
        )
        needs_renormalize = (
            '附號全' in self.rule_tokens or
            '附' in tail_addr_str or '臨' in tail_addr_str or '第' in tail_addr_str
        )
        if (
            head_tokens and
            not needs_renormalize and
            matched_head == head_addr_str and
            head_tokens[-1][Address.UNIT] in ('路', '街', '段', '巷', '弄') and
            (not tail_addr_str or tail_addr_str[0].isdecimal())
        ):
            self.tokens = (
                head_tokens+Address._tokenize_normalized(tail_addr_str)
                if tail_addr_str else list(head_tokens)
            )
        else:
            addr_str = matched_head+tail_addr_str
            self.tokens = (
                Address.tokenize(addr_str)
                if needs_renormalize else Address._tokenize_normalized(addr_str)
            )

    def __repr__(self):
        return f'Rule({self.flat()+"".join(self.rule_tokens)!r})'

    def get_last_pos(self):

        # except tokens reserved for rule token

        my_last_pos = len(self.tokens)-1
        my_last_pos -= bool(self.rule_tokens) and '全' not in self.rule_tokens
        my_last_pos -= '至' in self.rule_tokens

        return my_last_pos

    # the rule tokens which are only about one number and its sub-numbers
    OF_A_NO_RULE_TOKENS = frozenset(('附號全', '含附號', '及以上附號'))
    # the rule tokens of a range or a whole road
    RANGE_RULE_TOKENS = frozenset(('至', '以上', '以下', '含附號以下', '全'))

    def is_of_a_no(self):
        return bool(
            self.rule_tokens & Rule.OF_A_NO_RULE_TOKENS and
            not self.rule_tokens & Rule.RANGE_RULE_TOKENS
        )

    def is_single_no(self):
        '''Whether it is only about a number, e.g., 55號 or 99號 1樓.'''
        return (
            not self.rule_tokens and
            bool(self.tokens) and
            self.tokens[-1][Address.NO] != '' and
            self.tokens[-1][Address.UNIT] == '號'
        )

    def has_bound(self):
        return self.get_last_pos() < len(self.tokens)-1

    def get_no_range(self):
        '''Get the range of the encoded numbers which it covers, as (low, high,
        relaxed high).

        An upper bound without a sub-number covers all of its sub-numbers, e.g.,
        484之85號 is within 至484號; but 25之4號 isn't within 25之3號以下. It is
        what the relaxed high is for.'''

        if not self.rule_tokens:
            return (-UNBOUNDED, UNBOUNDED, UNBOUNDED)

        no, subno = self.parse(-1)
        my_no = encode_no(no, subno)
        # 7號 and 7之n號 are from first_of_no to last_of_no
        first_of_no, last_of_no = encode_no(no, 0), encode_no(no, MAX_SUBNO)
        relaxed_no = my_no if subno else last_of_no

        low, high, relaxed_high = -UNBOUNDED, UNBOUNDED, UNBOUNDED
        for rule_token in self.rule_tokens:

            if rule_token == '以上':
                range_ = (my_no, UNBOUNDED, UNBOUNDED)
            elif rule_token == '以下':
                range_ = (-UNBOUNDED, my_no, relaxed_no)
            elif rule_token == '至':
                asst_no, asst_subno = self.parse(-2)
                range_ = (encode_no(asst_no, asst_subno), my_no, relaxed_no)
                if '含附號全' in self.rule_tokens:
                    range_ = (
                        min(range_[0], first_of_no) if asst_no <= no else first_of_no,
                        last_of_no,
                        last_of_no,
                    )
            elif rule_token == '含附號':
                range_ = (first_of_no, last_of_no, last_of_no)
            elif rule_token == '附號全':
                range_ = (first_of_no+1, last_of_no, last_of_no)
            elif rule_token == '及以上附號':
                range_ = (my_no, last_of_no, last_of_no)
            elif rule_token == '含附號以下':
                range_ = (-UNBOUNDED, last_of_no, last_of_no)
            else:
                continue

            low = max(low, range_[0])
            high = min(high, range_[1])
            relaxed_high = min(relaxed_high, range_[2])

        return (low, high, relaxed_high)

    # the ranks of a match; the lower one goes first
    CLAIMS_SUBNO, MATCHED, WITHIN_UPPER_BOUND, WITHIN_NO = range(4)

    def get_relaxed_rank(self):
        '''Get the rank of a match which is only within the relaxed range.

        The upper bound of 至 is an ordinary match, so the order of the CSV
        decides, e.g., 106之1號 is within 100號至106號, not 106號至116號 which
        comes later; but the one of 以下 is the last resort, e.g., 313之1號 is
        within 單全, not 單313號以下. A number without a rule token goes after
        it, e.g., 156之7號 is within 156號 only if no other rule matches; 10之1號
        is within 雙10號以下, not 10號.'''

        if '至' in self.rule_tokens:
            return Rule.MATCHED
        if not self.rule_tokens:
            return Rule.WITHIN_NO
        return Rule.WITHIN_UPPER_BOUND

    def get_order(self, rank):
        '''Get the order of a match of the rank among the ones of the other
        rules; the lower goes first, and the CSV decides the equal ones.

        A sub-number within 以下 only, or then within a number without a rule
        token only, is the last resort. Otherwise the rule which matches more
        tokens exactly goes first, e.g., 150之41巷全 is more specific than
        150之41號至150之58號; then the rule which names the sub-number; and the
        rule without a bound, e.g., 單全, goes after the rules with a bound.'''

        order = max(rank, Rule.MATCHED)
        order = order << 10 | 1023-min(self.get_last_pos()+1, 1023)
        order = order << 2 | rank
        return order << 1 | (not self.has_bound())

    def compile(self, zipcode='', head_tokens=()):
        '''Compile it into the fields of a CompiledRule. Its tokens which are
        the same as the ones of the head address are left out, because all of
        the rules of the head address have them.'''

        last_pos = self.get_last_pos()
        len_head_tokens = len(head_tokens)
        head_tokens_list = head_tokens if isinstance(head_tokens, list) else list(head_tokens)

        start = len_head_tokens
        if (
            last_pos < len_head_tokens-1 or
            self.tokens[:len_head_tokens] != head_tokens_list or
            # its last token may not be equal, see CompiledRule.match
            (last_pos == len_head_tokens-1 and self.is_single_no())
        ):
            start = 0

        rule_tokens = self.rule_tokens
        names_subno = any('附號' in rule_token for rule_token in rule_tokens)
        if names_subno:
            claimed_nos = sorted({self.parse(-1)[0], self.parse(-2)[0]})
        else:
            tokens = self.tokens
            n_tokens = len(tokens)
            if (n_tokens >= 1 and tokens[-1][Address.SUBNO]) or (n_tokens >= 2 and tokens[-2][Address.SUBNO]):
                claimed_nos = sorted({
                    no for no, subno in (self.parse(-1), self.parse(-2)) if subno
                })
            else:
                claimed_nos = []

        parity = None
        low, high, relaxed_high = self.get_no_range()
        if '單' in rule_tokens:
            parity = 1
        if '雙' in rule_tokens:
            parity = 0

        flags = 0
        if not rule_tokens:
            flags |= CompiledRule.IS_BARE
        elif not self.is_of_a_no():
            flags |= CompiledRule.IS_RANGE
        if rule_tokens == {'全'} and self.floor_range is None:
            flags |= CompiledRule.IS_WHOLE
        if last_pos >= len(self.tokens)-1:
            flags |= CompiledRule.NO_BOUND
        flags |= self.get_relaxed_rank() << CompiledRule.RELAXED_RANK_SHIFT

        low_c = None if low == -UNBOUNDED else low
        high_c = None if high == UNBOUNDED else high
        relaxed_high_c = None if relaxed_high == UNBOUNDED else relaxed_high
        extra_tokens = self.tokens[start:last_pos+1]

        if (
            len_head_tokens and
            start == len_head_tokens and
            last_pos == len_head_tokens-1 and
            not extra_tokens and
            not claimed_nos and
            self.floor_range is None
        ):
            return [zipcode, parity, low_c, high_c, relaxed_high_c, flags]

        return [
            zipcode, parity, low_c, high_c, relaxed_high_c, flags,
            start, last_pos, extra_tokens, claimed_nos, self.floor_range,
        ]

    def match(self, addr, strict=False):
        '''Whether it matches an address. If it is strict, an upper bound or a
        number without a sub-number doesn't cover its sub-numbers.'''

        matched_as = CompiledRule(*self.compile()).match(addr.tokens)
        return matched_as is not None and not (
            strict and matched_as == CompiledRule.RELAXED
        )

_UNSET = object()

class RuleSet:
    '''The compiled rules of a head address, in the order of the CSV.'''

    __slots__ = ('head_tokens', 'rules', 'ranges', 'lanes', 'others', '_named_part_zipcode')

    def __init__(self, compiled_str):

        head_tokens, fields_list = json.loads(compiled_str)
        self.head_tokens = [tuple(token) for token in head_tokens]
        len_head_tokens = len(self.head_tokens)
        default_last_pos = len_head_tokens-1
        self._named_part_zipcode = _UNSET

        # Sort the rules out by the first token after the head address, so an
        # address is only compared with the ones which may match:
        self.rules = []
        # the ones about the number right after the head address
        self.ranges = []
        # the ones whose next token must have the same number and name, e.g.,
        # 5 of 5巷全 or 156號
        self.lanes = {}
        # the ones which don't start with the head address
        self.others = []

        for i, fields in enumerate(fields_list):
            if len(fields) == 6:
                rule = CompiledRule(*fields, len_head_tokens, default_last_pos)
                self.rules.append(rule)
                self.ranges.append((rule.low, rule.relaxed_high, i, rule))
            else:
                rule = CompiledRule(*fields)
                self.rules.append(rule)
                if rule.start != len_head_tokens:
                    self.others.append((i, rule))
                elif not rule.tokens:
                    self.ranges.append((rule.low, rule.relaxed_high, i, rule))
                else:
                    token = rule.tokens[0]
                    self.lanes.setdefault(token[Address.NO] or token[Address.NAME], []).append((i, rule))

    @property
    def named_part_zipcode(self):
        zipcode = self._named_part_zipcode
        if zipcode is _UNSET:
            zipcode = self._named_part_zipcode = self._get_named_part_zipcode()
        return zipcode

    @staticmethod
    def compile(head_addr_str, rule_str_zipcode_pairs, head_tokens=None):
        head_normalized = head_tokens is not None
        if head_tokens is None:
            head_tokens = Address.tokenize(head_addr_str)
        compiled_rules = [
            Rule(
                rule_str, head_addr_str,
                head_tokens=head_tokens, head_normalized=head_normalized,
            ).compile(zipcode, head_tokens)
            for rule_str, zipcode in rule_str_zipcode_pairs
        ]
        # Most roads (~78%) have a single plain 全 rule; store just the ZIP
        # code string instead of a full JSON RuleSet.
        if len(compiled_rules) == 1:
            rule = compiled_rules[0]
            if (
                len(rule) == 6 and
                rule[1] is None and rule[2] is None and rule[3] is None and rule[4] is None and
                (rule[5] & CompiledRule.IS_WHOLE) and
                rule[0] and rule[0][0] != '['
            ):
                return rule[0]
        return json.dumps([head_tokens, compiled_rules], ensure_ascii=False, separators=(',', ':'))

    def get_zipcode(self, tokens):
        '''Get the ZIP code of the rule which matches the tokens of an address
        the best, or None.'''

        best_order = 1 << 30
        best_i = 0
        best_zipcode = None

        len_head_tokens = len(self.head_tokens)
        if tokens[:len_head_tokens] == self.head_tokens:

            if len(tokens) > len_head_tokens:
                token = tokens[len_head_tokens]
                no, subno = parse_no(token)
                lane_rules = self.lanes.get(token[Address.NO] or token[Address.NAME]) if self.lanes else None
            else:
                no = subno = 0
                lane_rules = None

            # Rules in self.ranges already match head_tokens and have no extra
            # tokens, so match them directly with the parsed number and in
            # ascending CSV order (earlier i wins equal orders).
            if self.ranges:
                encoded_no = encode_no(no, subno)
                floor = None
                for low, relaxed_high, i, rule in self.ranges:
                    if low <= encoded_no <= relaxed_high:
                        if not encoded_no and not (rule.flags & CompiledRule.IS_BARE):
                            continue
                        if rule.parity is not None and (no & 1) != rule.parity:
                            continue
                        floor_range = rule.floor_range
                        if floor_range is not None:
                            if floor is None:
                                floor = get_floor(tokens, len_head_tokens)
                            fl_low, fl_high = floor_range
                            if (fl_low is not None and floor < fl_low) or (fl_high is not None and floor > fl_high):
                                continue
                        if encoded_no > rule.high:
                            matched_as = CompiledRule.RELAXED
                        elif subno and rule.claimed_nos and no in rule.claimed_nos:
                            matched_as = CompiledRule.CLAIMS_SUBNO
                        else:
                            matched_as = CompiledRule.MATCHED
                        order = rule.orders[matched_as]
                        if order < best_order:
                            best_order, best_i, best_zipcode = order, i, rule.zipcode

            if lane_rules:
                for i, rule in lane_rules:
                    matched_as = rule.match(tokens)
                    if matched_as is not None:
                        order = rule.orders[matched_as]
                        if order < best_order or (order == best_order and i < best_i):
                            best_order, best_i, best_zipcode = order, i, rule.zipcode

        if self.others:
            for i, rule in self.others:
                matched_as = rule.match(tokens)
                if matched_as is not None:
                    order = rule.orders[matched_as]
                    if order < best_order or (order == best_order and i < best_i):
                        best_order, best_i, best_zipcode = order, i, rule.zipcode

        return best_zipcode

    def _get_named_part_zipcode(self):
        '''Get the common part of the ZIP codes of the rules which cover the
        numbers right after the head address, e.g., 仁德路單3號至181巷, for a
        named part which follows it, e.g., 仁德路六六東1巷.'''

        rules = [rule for rule in self.rules if rule.last_pos == len(self.head_tokens)-1]

        # 全 covers what the other rules, which are about the numbers, don't,
        # e.g., 球場路文中巷 is within 球場路全, not 球場路單185號至199號.
        whole_zipcodes = {rule.zipcode for rule in rules if rule.flags & CompiledRule.IS_WHOLE}
        if len(whole_zipcodes) == 1:
            return whole_zipcodes.pop()

        # A rule of a number, e.g., 60號 or 1附號, is of a building or so; it
        # doesn't cover a named part.
        common_zipcode = None
        for rule in rules:
            if rule.flags & CompiledRule.IS_RANGE:
                common_zipcode = Directory.get_common_part(common_zipcode, rule.zipcode)

        return common_zipcode

def _db_path_to_ro_uri(db_path):
    path = os.path.abspath(os.fspath(db_path)).replace(os.sep, '/')
    if path.startswith('//'):
        uri = f'file:{path}'
    elif path.startswith('/'):
        uri = f'file://{path}'
    else:
        uri = f'file:///{path}'
    return uri.replace('%', '%25').replace('?', '%3F').replace('#', '%23')+'?mode=ro'

class _StaticRows:
    __slots__ = ('_rows',)

    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return self._rows

class _MemorySnapshotConnection:
    '''Read-only in-memory snapshot used after os.fork() on macOS, so a
    forked child never touches an inherited macOS libsqlite3 connection.'''

    __slots__ = ('compiled', 'gradual')

    def __init__(self, compiled, gradual):
        self.compiled = compiled
        self.gradual = gradual

    def execute(self, sql, params=()):
        if 'compiled' in sql:
            table = self.compiled
        elif 'gradual' in sql:
            table = self.gradual
        else:
            raise RuntimeError(f'unsupported query on forked :memory: index: {sql!r}')

        if len(params) == 2:
            low, high = params
            rows = [(k, v) for k, v in table.items() if low <= k < high]
        else:
            key = params[0]
            rows = [(table[key],)] if key in table else []

        return _StaticRows(rows)

    def close(self):
        self.compiled = {}
        self.gradual = {}

# Helper run in a fresh exec'd Python subprocess on macOS after os.fork().
# Calling macOS's system /usr/lib/libsqlite3.dylib in a forked child without
# exec() can SIGSEGV; running sqlite3 in a spawned helper avoids that crash.
_SQLITE_HELPER_SCRIPT = r'''
import json, sqlite3, sys

sys.stdin.reconfigure(encoding='utf-8')
sys.stdout.reconfigure(encoding='utf-8')

target, mode, index_version = sys.argv[1], sys.argv[2], int(sys.argv[3])
try:
    conn = sqlite3.connect(target, uri=(mode == 'ro'))
    if mode == 'ro' and conn.execute('pragma user_version;').fetchone()[0] != index_version:
        conn.close()
        sys.stdout.write(json.dumps({'error': 'OldIndex'}) + '\n')
        sys.stdout.flush()
        sys.exit(0)
except sqlite3.OperationalError as e:
    sys.stdout.write(json.dumps({'error': 'OperationalError', 'message': str(e)}) + '\n')
    sys.stdout.flush()
    sys.exit(0)

sys.stdout.write(json.dumps({'ok': True}) + '\n')
sys.stdout.flush()

for line in sys.stdin:
    req = json.loads(line)
    try:
        rows = conn.execute(req['sql'], req['params']).fetchall()
    except sqlite3.Error as e:
        sys.stdout.write(json.dumps({'error': type(e).__name__, 'message': str(e)}) + '\n')
    else:
        sys.stdout.write(json.dumps({'rows': rows}, ensure_ascii=False) + '\n')
    sys.stdout.flush()

conn.close()
'''

class _SubprocessConnection:
    '''SQLite query proxy backed by a clean exec'd helper subprocess, used in
    forked processes on macOS so they never call into macOS libsqlite3.'''

    __slots__ = ('_proc',)

    def __init__(self, db_path, read_only=True, index_version=0):
        import subprocess

        target = _db_path_to_ro_uri(db_path) if read_only else os.fspath(db_path)
        mode = 'ro' if read_only else 'rw'
        self._proc = subprocess.Popen(
            [sys.executable, '-I', '-c', _SQLITE_HELPER_SCRIPT, target, mode, str(index_version)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            encoding='utf-8',
        )

        line = self._proc.stdout.readline()
        if not line:
            self.close()
            raise sqlite3.OperationalError(f'unable to open database file: {db_path}')

        resp = json.loads(line)
        if 'error' in resp:
            self.close()
            if resp['error'] == 'OldIndex':
                raise RuntimeError(
                    f'{db_path} is not an index of this version; delete it and '
                    'build it by python -m zipcodetw.builder'
                )
            raise sqlite3.OperationalError(resp.get('message', ''))

    def execute(self, sql, params=()):
        proc = self._proc
        if proc is None:
            raise sqlite3.ProgrammingError('Cannot operate on a closed database.')
        proc.stdin.write(json.dumps({'sql': sql, 'params': list(params)}, ensure_ascii=False)+'\n')
        proc.stdin.flush()
        line = proc.stdout.readline()
        if not line:
            self.close()
            raise sqlite3.OperationalError('sqlite helper process terminated unexpectedly')
        resp = json.loads(line)
        if 'error' in resp:
            err_cls = getattr(sqlite3, resp['error'], sqlite3.DatabaseError)
            raise err_cls(resp.get('message', ''))
        return _StaticRows([tuple(row) for row in resp['rows']])

    def close(self):
        proc = self._proc
        if proc is None:
            return
        self._proc = None
        try:
            if proc.stdin is not None:
                proc.stdin.close()
        except OSError:
            pass
        try:
            if proc.stdout is not None:
                proc.stdout.close()
        except OSError:
            pass
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()
            proc.wait()

class Directory:

    @staticmethod
    def get_common_part(str_a, str_b):

        if str_a is None: return str_b
        if str_b is None: return str_a

        i = 0 # for the case range is empty
        for i in range(min(len(str_a), len(str_b))):
            if str_a[i] != str_b[i]:
                break
        else:
            i += 1

        return str_a[:i]

    # Bump whenever the compiled table format changes so older .db files fail
    # loudly instead of mis-decoding rules.
    INDEX_VERSION = 2

    # The most areas, e.g., 臺北市信義區, to keep in the memory; the post office
    # has 371.
    MAX_AREAS = 512
    # the most other keys to keep in the memory
    MAX_KEYS = 4096

    def __init__(self, db_path, keep_alive=False):
        self.db_path = db_path
        # The connection which loads the CSV is kept if keep_alive is true. An
        # in-memory index needs it. Otherwise it is closed after loading, and
        # find opens a read-only one, which is always kept.
        self.keep_alive = keep_alive
        self.cur = None
        # The connection is shared by the threads, one at a time.
        self.lock = threading.RLock()
        self.conn = None
        self._finalizer = None
        self._memory_snapshot = None
        self._clear_cache()
        Directory._directories.add(self)

    def _clear_cache(self):
        # area_str -> (head_addr_str -> RuleSet or its str, addr_str -> zipcode)
        self._areas = {}
        self._rule_sets = {}
        self._zipcodes = {}

    def close(self):
        '''Close the connection, if any. It is opened again when needed, except
        that an in-memory index is lost.'''
        with self.lock:
            if self._finalizer is not None:
                self._finalizer()
            self.conn = self._finalizer = None
            self._clear_cache()

    def _open(self, read_only, for_query=False):

        if sys.platform == 'darwin' and Directory._in_forked_child and for_query and self.db_path != ':memory:':
            conn = _SubprocessConnection(self.db_path, read_only=read_only, index_version=Directory.INDEX_VERSION)
            self.conn = conn
            self._finalizer = weakref.finalize(self, conn.close)
            return

        if read_only:
            uri = _db_path_to_ro_uri(self.db_path)
            conn = sqlite3.connect(uri, uri=True, check_same_thread=False)
        else:
            conn = sqlite3.connect(self.db_path, check_same_thread=False)

        self.conn = conn
        # it is closed with the directory, or at exit
        self._finalizer = weakref.finalize(self, conn.close)

        if read_only and conn.execute('pragma user_version;').fetchone()[0] != Directory.INDEX_VERSION:
            self.close()
            raise RuntimeError(
                f'{self.db_path} is not an index of this version; delete it and '
                'build it by python -m zipcodetw.builder'
            )

    def _query(self, sql, params):

        with self.lock:

            if self.conn is None:
                self._open(read_only=not self.keep_alive, for_query=True)

            return self.conn.execute(sql, params).fetchall()

    # every directory, for a forked process
    _directories = weakref.WeakSet()
    _inherited_conns = []
    _in_forked_child = False

    @staticmethod
    def _before_fork():
        '''On macOS, snapshot an in-memory SQLite index into plain dicts before
        forking, because macOS libsqlite3 may crash with SIGSEGV if touched in
        the forked child.'''

        for dir_ in list(Directory._directories):
            if dir_.db_path == ':memory:' and isinstance(dir_.conn, sqlite3.Connection):
                if dir_.lock.acquire(blocking=False):
                    try:
                        tables = {
                            row[0]
                            for row in dir_.conn.execute(
                                "select name from sqlite_master where type = 'table';"
                            )
                        }
                        compiled = (
                            dict(dir_.conn.execute('select addr_str, rules from compiled;'))
                            if 'compiled' in tables else {}
                        )
                        gradual = (
                            dict(dir_.conn.execute('select addr_str, zipcode from gradual;'))
                            if 'gradual' in tables else {}
                        )
                        dir_._memory_snapshot = (compiled, gradual)
                    finally:
                        dir_.lock.release()

    @staticmethod
    def _after_fork_in_parent():
        for dir_ in list(Directory._directories):
            dir_._memory_snapshot = None

    @staticmethod
    def _after_fork_in_child():
        '''A connection must not be used, nor closed, in a forked process, and
        the lock may be held by a thread which doesn't exist there. An in-memory
        index has no file to share, and is lost without its connection; on macOS
        it switches to the pure-Python snapshot taken before the fork.'''

        Directory._in_forked_child = True

        for dir_ in list(Directory._directories):
            dir_.lock = threading.RLock()
            if sys.platform == 'darwin':
                if dir_.conn is not None and not isinstance(dir_.conn, _MemorySnapshotConnection):
                    dir_._finalizer.detach()
                    Directory._inherited_conns.append(dir_.conn)
                    dir_.conn = dir_._finalizer = None
                if dir_._memory_snapshot is not None:
                    conn = _MemorySnapshotConnection(*dir_._memory_snapshot)
                    dir_.conn = conn
                    dir_._finalizer = weakref.finalize(dir_, conn.close)
                    dir_._memory_snapshot = None
            elif dir_.conn is not None and dir_.db_path != ':memory:':
                dir_._finalizer.detach()
                Directory._inherited_conns.append(dir_.conn)
                dir_.conn = dir_._finalizer = None

    def create_tables(self):

        # the rules as they are in the CSV
        self.cur.execute('''
            create table if not exists precise (
                addr_str text,
                rule_str text,
                zipcode  text,
                primary key (addr_str, rule_str)
            );
        ''')

        # the rules of each head address in precise, compiled for find
        self.cur.execute('''
            create table if not exists compiled (
                addr_str text primary key,
                rules    text
            ) without rowid;
        ''')

        self.cur.execute('''
            create table if not exists gradual (
                addr_str text primary key,
                zipcode  text
            ) without rowid;
        ''')

        self.cur.execute(f'pragma user_version = {Directory.INDEX_VERSION};')

    def compile_rules(self, addr_strs, head_tokens_by_addr=None):
        '''Compile the rules of the head addresses again.'''

        compiled_rows = []
        for addr_str in addr_strs:
            self.cur.execute('''
                select   rule_str, zipcode
                from     precise
                where    addr_str = ?
                -- The rules may overlap; keep them in the order of the CSV.
                order by rowid;
            ''', (addr_str,))
            head_tokens = head_tokens_by_addr.get(addr_str) if head_tokens_by_addr else None
            compiled_rows.append((
                addr_str, RuleSet.compile(addr_str, self.cur.fetchall(), head_tokens)
            ))

        if compiled_rows:
            self.cur.executemany('replace into compiled values (?, ?);', compiled_rows)

    def put_precise(self, addr_str, rule_str, zipcode):

        self.cur.execute('insert or ignore into precise values (?, ?, ?);', (
            addr_str,
            rule_str,
            zipcode
        ))

        return self.cur.rowcount

    def put_gradual(self, addr_str, zipcode):

        self.cur.execute('''
            select zipcode
            from   gradual
            where  addr_str = ?;
        ''', (addr_str,))

        row = self.cur.fetchone()
        if row is None:
            stored_zipcode = None
        else:
            stored_zipcode = row[0]

        self.cur.execute('replace into gradual values (?, ?);', (
            addr_str,
            Directory.get_common_part(stored_zipcode, zipcode),
        ))

        return self.cur.rowcount

    @staticmethod
    def _build_head_info(head_addr_str):
        tokens = Address.tokenize(head_addr_str)
        parts = [name+unit if name else no+subno+unit for no, subno, name, unit in tokens]
        addr_str = ''.join(parts)
        len_tokens = len(parts)
        gradual_keys = [
            ''.join(parts[f:l+1])
            for f in range(len_tokens)
            for l in range(f, len_tokens)
        ]
        if len_tokens >= 3:
            gradual_keys.append(parts[0]+parts[2])
        return (addr_str, tokens, tuple(dict.fromkeys(gradual_keys)))

    def put(self, head_addr_str, tail_rule_str, zipcode):

        addr_str, _, gradual_keys = Directory._build_head_info(head_addr_str)

        # (a, b, c)

        rule_str = head_addr_str+tail_rule_str
        is_new = self.put_precise(addr_str, rule_str, zipcode)

        # The post office gives several ZIP codes to a same rule. Its API gives
        # the smallest one of a single number, e.g., 大同路55號; otherwise the
        # first one is kept, unless load_override_csv changes it.
        if not is_new and Rule(rule_str, head_addr_str).is_single_no():
            self.cur.execute('''
                update precise
                set    zipcode = min(zipcode, ?)
                where  addr_str = ? and rule_str = ?;
            ''', (zipcode, addr_str, rule_str))

        # (a, b, c) -> (a,); (a, b); (a, b, c); (b,); (b, c); (c,)
        for key in gradual_keys:
            self.put_gradual(key, zipcode)

        return addr_str

    def within_a_transaction(method):

        @wraps(method)
        def method_wrapper(self, *args, **kargs):

            with self.lock:

                if not self.keep_alive:
                    # the one of find is read-only
                    self.close()
                if self.conn is None:
                    self._open(read_only=False)
                self.cur = self.conn.cursor()

                try:
                    retval = method(self, *args, **kargs)
                except BaseException:
                    self.conn.rollback()
                    raise
                else:
                    self.conn.commit()
                finally:
                    self.cur.close()
                    self.cur = None
                    self._clear_cache()
                    if not self.keep_alive:
                        self.close()

                return retval

        return method_wrapper

    @within_a_transaction
    def load_chp_csv(self, chp_csv_lines):

        self.create_tables()

        lines_iter = iter(chp_csv_lines)
        next(lines_iter)

        was_empty = self.cur.execute('select 1 from precise limit 1;').fetchone() is None
        has_gradual = (
            not was_empty or
            self.cur.execute('select 1 from gradual limit 1;').fetchone() is not None
        )

        head_cache = {}
        head_tokens_by_addr = {}
        gradual_updates = {}
        get_common_part = Directory.get_common_part

        if was_empty:

            precise_map = {}
            precise_rows = []
            rules_by_addr = {}

            for row in csv.reader(lines_iter):
                zipcode = row[0]
                head_addr_str = ''.join(row[1:-1])
                tail_rule_str = row[-1]

                head_info = head_cache.get(head_addr_str)
                if head_info is None:
                    head_info = head_cache[head_addr_str] = Directory._build_head_info(head_addr_str)
                    addr_str, tokens, _ = head_info
                    if '-' not in addr_str:
                        head_tokens_by_addr[addr_str] = tokens

                addr_str, _, gradual_keys = head_info
                rule_str = head_addr_str+tail_rule_str
                key = (addr_str, rule_str)
                idx = precise_map.get(key)
                if idx is None:
                    idx = len(precise_rows)
                    precise_map[key] = idx
                    precise_rows.append([addr_str, rule_str, zipcode])
                    rules_by_addr.setdefault(addr_str, []).append(idx)
                elif zipcode < precise_rows[idx][2] and Rule(rule_str, head_addr_str).is_single_no():
                    precise_rows[idx][2] = zipcode

                for gkey in gradual_keys:
                    stored = gradual_updates.get(gkey)
                    if stored is None:
                        if has_gradual:
                            existing = self.cur.execute(
                                'select zipcode from gradual where addr_str = ?;', (gkey,)
                            ).fetchone()
                            gradual_updates[gkey] = (
                                get_common_part(existing[0], zipcode)
                                if existing is not None else zipcode
                            )
                        else:
                            gradual_updates[gkey] = zipcode
                    elif not zipcode.startswith(stored):
                        gradual_updates[gkey] = get_common_part(stored, zipcode)

            if precise_rows:
                self.cur.executemany('insert into precise values (?, ?, ?);', precise_rows)
            if gradual_updates:
                self.cur.executemany('replace into gradual values (?, ?);', gradual_updates.items())
            if rules_by_addr:
                compiled_rows = [
                    (
                        addr_str,
                        RuleSet.compile(
                            addr_str,
                            [(precise_rows[i][1], precise_rows[i][2]) for i in idxs],
                            head_tokens_by_addr.get(addr_str),
                        ),
                    )
                    for addr_str, idxs in rules_by_addr.items()
                ]
                self.cur.executemany('replace into compiled values (?, ?);', compiled_rows)

        else:

            # a dict keeps the order
            head_addr_strs = {}
            for row in csv.reader(lines_iter):
                zipcode = row[0]
                head_addr_str = ''.join(row[1:-1])
                tail_rule_str = row[-1]

                head_info = head_cache.get(head_addr_str)
                if head_info is None:
                    head_info = head_cache[head_addr_str] = Directory._build_head_info(head_addr_str)
                    addr_str, tokens, _ = head_info
                    if '-' not in addr_str:
                        head_tokens_by_addr[addr_str] = tokens

                addr_str, _, gradual_keys = head_info
                rule_str = head_addr_str+tail_rule_str
                is_new = self.put_precise(addr_str, rule_str, zipcode)
                if not is_new and Rule(rule_str, head_addr_str).is_single_no():
                    self.cur.execute('''
                        update precise
                        set    zipcode = min(zipcode, ?)
                        where  addr_str = ? and rule_str = ?;
                    ''', (zipcode, addr_str, rule_str))

                for gkey in gradual_keys:
                    stored = gradual_updates.get(gkey)
                    if stored is None:
                        existing = self.cur.execute(
                            'select zipcode from gradual where addr_str = ?;', (gkey,)
                        ).fetchone()
                        gradual_updates[gkey] = (
                            get_common_part(existing[0], zipcode)
                            if existing is not None else zipcode
                        )
                    elif not zipcode.startswith(stored):
                        gradual_updates[gkey] = get_common_part(stored, zipcode)

                head_addr_strs[addr_str] = None

            if gradual_updates:
                self.cur.executemany('replace into gradual values (?, ?);', gradual_updates.items())
            self.compile_rules(head_addr_strs, head_tokens_by_addr)

    @within_a_transaction
    def load_override_csv(self, override_csv_lines):
        '''Change the ZIP codes of the rules which are already loaded. The
        columns are the same as the ones of load_chp_csv. A rule which isn't
        loaded raises ValueError.'''

        lines_iter = iter(override_csv_lines)
        next(lines_iter)

        for row in csv.reader(lines_iter):

            head_addr_str = ''.join(row[1:-1])
            addr_str = Address(head_addr_str).flat()
            self.cur.execute('''
                update precise
                set    zipcode = ?
                where  addr_str = ? and rule_str = ?;
            ''', (row[0], addr_str, head_addr_str+row[-1]))

            if self.cur.rowcount != 1:
                raise ValueError(f'no such rule to override: {row!r}')

            self.compile_rules([addr_str])

    def get_area(self, area_str):
        '''Get everything whose key starts with an area, e.g., 臺北市信義區, as
        (head_addr_str -> RuleSet or its str, addr_str -> zipcode). The addresses
        of an area usually come together, and most of the keys which find looks
        up don't exist, so it is much faster than querying the keys.'''

        # What is read before loading must not go into the cache after it, so
        # the cache is got first.
        areas = self._areas
        area = areas.get(area_str)
        if area is None:

            # the last char goes after the other ones
            params = (area_str, area_str+'\U0010ffff')
            area = (
                dict(self._query('''
                    select addr_str, rules
                    from   compiled
                    where  addr_str >= ? and addr_str < ?;
                ''', params)),
                dict(self._query('''
                    select addr_str, zipcode
                    from   gradual
                    where  addr_str >= ? and addr_str < ?;
                ''', params)),
            )

            with self.lock:
                while len(areas) >= Directory.MAX_AREAS:
                    del areas[next(iter(areas))]
                areas[area_str] = area

        return area

    def get_rule_set(self, addr_str, area_str=None):
        '''Get the rules of a head address, or None. The area is the start of the
        address, if known.'''

        if area_str and addr_str.startswith(area_str):
            rule_sets = self.get_area(area_str)[0]
            rule_set = rule_sets.get(addr_str)
        else:
            rule_sets = self._rule_sets
            try:
                rule_set = rule_sets[addr_str]
            except KeyError:
                rows = self._query('select rules from compiled where addr_str = ?;', (addr_str,))
                rule_set = rows[0][0] if rows else None
                if len(rule_sets) >= Directory.MAX_KEYS:
                    rule_sets.clear()
                rule_sets[addr_str] = rule_set

        if type(rule_set) is str and rule_set[0] == '[':
            rule_set = rule_sets[addr_str] = RuleSet(rule_set)

        return rule_set

    def get_gradual_zipcode(self, addr_str, area_str=None):

        if area_str and addr_str.startswith(area_str):
            return self.get_area(area_str)[1].get(addr_str)

        zipcodes = self._zipcodes
        try:
            return zipcodes[addr_str]
        except KeyError:
            rows = self._query('select zipcode from gradual where addr_str = ?;', (addr_str,))
            zipcode = rows[0][0] if rows else None
            if len(zipcodes) >= Directory.MAX_KEYS:
                zipcodes.clear()
            zipcodes[addr_str] = zipcode
            return zipcode

    @staticmethod
    def get_area_str(tokens):
        '''Get the first two tokens, which are usually the city and the district.
        It is None if there aren't more tokens, as the area may be a whole
        city.'''
        return ''.join(tokens[0]+tokens[1]) if len(tokens) > 2 else None

    # the number of a 鄰, which may follow a village written without its 村 or
    # 里, e.g., 達卡努瓦3鄰
    NEIGHBORHOOD_NO_RE = re.compile(r'[\d一二三四五六七八九十]+$')

    def get_unnumbered_lane_tokens_list(self, tokens):
        '''List the tokens with a numbered lane name which isn't in the
        directory, e.g., 邱厝北1巷, turned into the lane name without the
        number, e.g., 邱厝北巷.'''

        tokens_list = []
        area_str = Directory.get_area_str(tokens)
        for k in range(len(tokens)-1):
            token, next_token = tokens[k], tokens[k+1]
            if (
                token[Address.NAME] and not token[Address.UNIT] and
                next_token[Address.NO] and not next_token[Address.SUBNO] and
                next_token[Address.UNIT] == '巷' and
                # e.g., 復興3巷 is in the directory, so it isn't 復興巷, even
                # if there is a 村 or 里 before it
                not any(
                    self.get_rule_set(''.join(''.join(t) for t in lane_tokens[f:]), area_str)
                    for lane_tokens in (
                        tokens[:k+2],
                        [t for t in tokens[:k+2] if t[Address.UNIT] not in ('村', '里')],
                    )
                    for f in range(len(lane_tokens)-1)
                )
            ):
                tokens_list.append(
                    tokens[:k]+
                    [('', '', token[Address.NAME], '巷')]+
                    tokens[k+2:]
                )

        return tokens_list

    # The longest village has 5 chars with its 村 or 里, e.g., 達卡努瓦里.
    MAX_VILLAGE_LEN = 5

    @staticmethod
    def rejoin_village(tokens):
        '''Rejoin a village whose name contains a unit char, e.g., 頂街里 or
        大里里, which is tokenized as 頂街 or 大里 and 里...; it comes right
        after the district, e.g., 大肚區頂街里1鄰.

        A village has at least 3 chars with its 村 or 里, except 東村 and
        西村, so 大里 isn't one but 仕和里 of 仕和里里林西路 is.'''

        for k in range(2, min(len(tokens), 4)):
            district, village, rest = tokens[k-2], tokens[k-1], tokens[k]
            if not (
                district[Address.UNIT] in ('鄉', '鎮', '市', '區') and
                village[Address.NAME] and
                # the 村 or 里 which may be of the village
                (rest[Address.NAME][:1] in ('村', '里') or rest[Address.UNIT] in ('村', '里'))
            ):
                continue

            village_unit = village[Address.UNIT]
            is_too_short = (
                village_unit in ('村', '里') and
                len(village[Address.NAME]) == 1
            )

            if (
                # e.g., 頂街 and 里1鄰, or 大里 and 里1鄰
                rest[Address.NAME][:1] in ('村', '里') and (
                    is_too_short or
                    village_unit in ('街', '路', '段', '巷', '弄', '鄉', '鎮', '市')
                )
            ):
                len_rest_of_village = 1
            elif (
                # e.g., 五里 and 林里, but not 大里 and 路中里 of 大里路中里巷
                is_too_short and
                not (village_unit == '村' and village[Address.NAME] in ('東', '西')) and
                rest[Address.UNIT] in ('村', '里') and
                rest[Address.NAME][:1] not in ('街', '路', '段', '巷', '弄')
            ):
                len_rest_of_village = len(''.join(rest))
            else:
                continue

            village_str = ''.join(village)
            rest_str = ''.join(''.join(token) for token in tokens[k:])
            village_str += rest_str[:len_rest_of_village]
            if len(village_str) > Directory.MAX_VILLAGE_LEN:
                continue

            return (
                tokens[:k-1]+
                [('', '', village_str[:-1], village_str[-1])]+
                Address.TOKEN_RE.findall(rest_str[len_rest_of_village:])
            )

        return tokens

    def find(self, addr_str):

        tokens = Directory.rejoin_village(Address.tokenize(addr_str))

        # The 鄰 is never a part of the head address, but the 村 or 里 may be,
        # e.g., 通南里中山路. A village written without its 村 or 里 sticks to
        # the 鄰, e.g., 達卡努瓦3鄰, and is dropped with it.
        tokens = [
            token for token in tokens
            if not (
                token[Address.UNIT] == '鄰' and
                Directory.NEIGHBORHOOD_NO_RE.search(token[Address.NAME])
            )
        ]

        zipcode = self.find_tokens(tokens)

        # A lane named after its number, e.g., 七二北巷, is within 72巷. The
        # number is more exact than what the ranges of the road have in common,
        # so it wins a tie.
        lane_tokens = self.get_lane_of_no_tokens(tokens)
        if lane_tokens:
            lane_zipcode = self.find_tokens(lane_tokens)
            if len(lane_zipcode) >= len(zipcode):
                zipcode = lane_zipcode

        # A numbered lane name which isn't in the directory may be within the
        # lane without the number, e.g., 邱厝北1巷 is within 邱厝北巷.
        if len(zipcode) < 6:
            for unnumbered_tokens in self.get_unnumbered_lane_tokens_list(tokens):
                unnumbered_zipcode = self.find_tokens(unnumbered_tokens)
                if len(unnumbered_zipcode) > len(zipcode):
                    zipcode = unnumbered_zipcode

        # A road which isn't in the directory may be misspelled, e.g., 鎮東2巷
        # is 鎮東路2巷.
        if len(zipcode) < 6:
            for respelled_tokens in self.get_respelled_road_tokens_list(tokens):
                respelled_zipcode = self.find_tokens(respelled_tokens)
                if len(respelled_zipcode) > len(zipcode):
                    zipcode = respelled_zipcode

        # A number right after a place which isn't in the directory, e.g., the
        # old address 玉庫106號, may be within the road of the same name.
        if len(zipcode) < 6:
            road_zipcode = self.get_road_of_place_zipcode(tokens)
            if road_zipcode and len(road_zipcode) > len(zipcode):
                zipcode = road_zipcode

        return zipcode

    def get_respelled_road_tokens_list(self, tokens):
        '''List the tokens with a road which isn't in the directory turned
        into the one which is:

        - the 路 before a lane is omitted, e.g., 鎮東2巷 is 鎮東路2巷, and
          松埔南巷 is 松埔路南巷;
        - the 路 and 街 of a numbered road are confused, e.g., 綏遠2路 is
          綏遠2街. A road without a number, e.g., 苓中街, is left alone; the
          post office doesn't take it as 苓中路.

        The 村 or 里 before the road is dropped.'''

        tokens_list = []
        area_str = Directory.get_area_str(tokens)
        for k, token in enumerate(tokens):
            name, unit = token[Address.NAME], token[Address.UNIT]
            next_token = tokens[k+1] if k+1 < len(tokens) else ('', '', '', '')
            if not name:
                continue

            len_road = 1
            if not unit and next_token[Address.NO] and next_token[Address.UNIT] == '巷':
                # the lane itself is in the directory, e.g., 復興3巷
                len_road = 2
                road_tokens = [('', '', name, '路')]
                rest_tokens = tokens[k+1:]
            elif unit == '巷' and len(name) > 2 and name[-1] in '東西南北':
                road_tokens = [('', '', name[:-1], '路'), ('', '', name[-1], '巷')]
                rest_tokens = tokens[k+1:]
            elif unit in ('路', '街') and name[-1].isdigit():
                road_tokens = [('', '', name, '街' if unit == '路' else '路')]
                rest_tokens = tokens[k+1:]
            else:
                continue

            area_tokens = [t for t in tokens[:k] if t[Address.UNIT] not in ('村', '里')]

            def is_in_directory(road_tokens):
                return self.get_rule_set(
                    ''.join(''.join(t) for t in area_tokens+road_tokens), area_str
                ) is not None

            if (
                is_in_directory(road_tokens) and
                not is_in_directory(tokens[k:k+1]) and
                not is_in_directory(tokens[k:k+len_road])
            ):
                tokens_list.append(area_tokens+road_tokens+rest_tokens)

        return tokens_list

    # the name of a lane by a number of the road, e.g., 七二北 of 七二北巷; a
    # single digit, e.g., 八北巷, may just be a name
    LANE_OF_NO_RE = re.compile(r'''
        (?:
            (?P<digits>[\d一二三四五六七八九〇零]{2,})
            |
            (?P<tens>[二三四五六七八九]?)十(?P<ones>[一二三四五六七八九]?)
        )
        [東西南北]
    ''', re.X)

    CHINESE_DIGIT_MAP = str.maketrans('一二三四五六七八九〇零', '12345678900')

    def get_lane_of_no_tokens(self, tokens):
        '''Get the tokens with a lane named after a number of the road and a
        direction, e.g., 遊園路1段七二北巷, turned into the lane of the number,
        e.g., 遊園路1段72巷. The lane may be numbered, e.g., 七二北3巷; it must
        not be in the directory itself. The 村 or 里 before it is dropped. It
        is None if there is no such lane.'''

        # most of the addresses don't have one
        for token in tokens:
            if token[Address.NAME][-1:] in ('東', '西', '南', '北') and token[Address.UNIT] in ('', '巷'):
                break
        else:
            return None

        tokens = [t for t in tokens if t[Address.UNIT] not in ('村', '里')]

        for k in range(1, len(tokens)):
            token = tokens[k]
            m = Directory.LANE_OF_NO_RE.fullmatch(token[Address.NAME])
            if not m or tokens[k-1][Address.UNIT] not in ('路', '街', '段'):
                continue

            if token[Address.UNIT] == '巷':
                end = k+1
            elif (
                not token[Address.UNIT] and k+1 < len(tokens) and
                tokens[k+1][Address.NO] and tokens[k+1][Address.UNIT] == '巷'
            ):
                end = k+2
            else:
                continue

            # e.g., 民族街147北3巷 has its own rules
            if self.get_rule_set(
                ''.join(''.join(t) for t in tokens[:end]), Directory.get_area_str(tokens)
            ) is not None:
                continue

            if m.group('digits'):
                no = m.group('digits').translate(Directory.CHINESE_DIGIT_MAP)
            else:
                no = (
                    (m.group('tens') or '一')+(m.group('ones') or '〇')
                ).translate(Directory.CHINESE_DIGIT_MAP)

            return tokens[:k]+[(str(int(no)), '', '', '巷')]+tokens[end:]

        return None

    # the units of a road named after a place, e.g., 玉庫路 of 玉庫
    ROAD_OF_PLACE_UNITS = ('路', '街')

    def get_road_of_place_zipcode(self, tokens):
        '''Get the ZIP code of the roads named after a place which is followed
        by a number, e.g., 玉庫路 of 玉庫106號, if their rules which cover more
        than one number agree; a rule of a single number, e.g., 475號, is of
        a building. The place must not be in the directory itself, and the 村
        or 里 before it is ignored.'''

        area_str = Directory.get_area_str(tokens)
        for k in range(len(tokens)-1):
            token, next_token = tokens[k], tokens[k+1]
            if not (
                token[Address.NAME] and not token[Address.UNIT] and
                next_token[Address.NO] and next_token[Address.UNIT] == '號'
            ):
                continue

            area_tokens = [t for t in tokens[:k] if t[Address.UNIT] not in ('村', '里')]

            # A place in the directory, e.g., 福星 of 福星街, has its own rules.
            if self.get_rule_set(
                ''.join(''.join(t) for t in area_tokens+[token]), area_str
            ) is not None:
                continue

            zipcodes = set()
            for unit in Directory.ROAD_OF_PLACE_UNITS:
                road_addr_str = ''.join(
                    ''.join(t) for t in area_tokens+[('', '', token[Address.NAME], unit)]
                )
                rule_set = self.get_rule_set(road_addr_str, area_str)
                if rule_set is not None:
                    if type(rule_set) is str:
                        zipcodes.add(rule_set)
                    else:
                        zipcodes.update(
                            rule.zipcode for rule in rule_set.rules
                            if rule.flags & CompiledRule.IS_RANGE
                        )

            if len(zipcodes) == 1:
                return zipcodes.pop()

        return None

    def find_tokens(self, tokens):

        len_tokens = len(tokens)

        # Precompute the flattened prefix of each token length once rather than
        # joining tokens[:i] on every iteration.
        prefixes = ['']
        prefix = ''
        for no, subno, name, unit in tokens:
            prefix += name+unit if name else no+subno+unit
            prefixes.append(prefix)

        if len_tokens > 2 and prefixes[2]:
            area_rule_sets, area_gradual = self.get_area(prefixes[2])
        else:
            area_rule_sets = area_gradual = None

        # find the longest head address which doesn't end with a number
        start_len = len_tokens
        while start_len > 0 and tokens[start_len-1][Address.NO] and parse_no(tokens[start_len-1]) != (0, 0):
            start_len -= 1

        # The tokens after start_len are numbers, but they may still be a part
        # of the head address, e.g., 鼎金六巷.
        for i in range(len_tokens, 0, -1):

            addr_str = prefixes[i]
            head_addr_str = addr_str
            head_len = i
            in_area = area_rule_sets is not None and i >= 2

            if in_area:
                rule_set = area_rule_sets.get(addr_str)
                if type(rule_set) is str and rule_set[0] == '[':
                    rule_set = area_rule_sets[addr_str] = RuleSet(rule_set)
            else:
                rule_set = self.get_rule_set(addr_str)

            # for handling insignificant tokens and redundant unit
            if (
                # It only runs once, and must be the first iteration.
                i == start_len and
                len_tokens >= 4 and
                tokens[2][Address.UNIT] in '村里' and
                rule_set is None
            ):

                tokens = list(tokens)
                if tokens[3][Address.UNIT] == '號' and not (
                    # 三號路 is tokenized as 3號 and 路; its 3號 isn't a house
                    # number
                    len_tokens >= 5 and
                    tokens[4][Address.NAME][:1] in ('路', '街', '巷')
                ):
                    # empty the redundant unit in the token
                    tokens[2] = ('', '', tokens[2][Address.NAME], '')
                else:
                    # delete insignificant token (whose unit is 村 or 里)
                    del tokens[2]

                prefix = prefixes[2]
                prefixes = prefixes[:3]
                for no, subno, name, unit in tokens[2:]:
                    prefix += name+unit if name else no+subno+unit
                    prefixes.append(prefix)

                # the longest head address goes first, e.g., 東一巷
                for j in range(len(tokens), 2, -1):
                    head_addr_str = prefixes[j]
                    rule_set = area_rule_sets.get(head_addr_str)
                    if rule_set is not None:
                        head_len = j
                        if type(rule_set) is str and rule_set[0] == '[':
                            rule_set = area_rule_sets[head_addr_str] = RuleSet(rule_set)
                        break

            if rule_set is not None:

                if type(rule_set) is str:
                    # A single plain 全 rule matches any address that continues
                    # past the head address (whether a house number or a named
                    # part); a bare road falls through to gradual.
                    if head_len < len(tokens):
                        return rule_set
                else:
                    zipcode = rule_set.get_zipcode(tokens)
                    if zipcode is not None:
                        return zipcode

                    # No rule matches a named part after the head address, e.g.,
                    # 仁德路六六東1巷; it is within the ranges of the head address.
                    len_head_tokens = len(rule_set.head_tokens)
                    if (
                        len_head_tokens < len(tokens) and
                        (not tokens[len_head_tokens][Address.NO] or parse_no(tokens[len_head_tokens]) == (0, 0))
                    ):
                        named_part_zipcode = rule_set.named_part_zipcode
                        if named_part_zipcode and len(named_part_zipcode) > len(
                            (area_gradual.get(head_addr_str) if in_area else self.get_gradual_zipcode(head_addr_str)) or ''
                        ):
                            return named_part_zipcode

            # A head address ends with a number, e.g., 鼎金六巷, is trusted
            # only if it has its own rules; 中山東路一段276巷 may just be
            # a part of 中山東路一段276巷中興二村.
            elif i > start_len:
                continue

            # If the 村 or 里 was deleted, the head address without it which has
            # rules goes first, e.g., 下橋6巷 of 樹義里下橋6巷 without a number.
            if in_area:
                gzipcode = (
                    rule_set is not None and area_gradual.get(head_addr_str) or
                    area_gradual.get(addr_str)
                )
            else:
                gzipcode = (
                    rule_set is not None and self.get_gradual_zipcode(head_addr_str) or
                    self.get_gradual_zipcode(addr_str)
                )
            if gzipcode:
                return gzipcode

        return ''

if sys.platform == 'darwin':
    os.register_at_fork(
        before=Directory._before_fork,
        after_in_parent=Directory._after_fork_in_parent,
        after_in_child=Directory._after_fork_in_child,
    )
elif hasattr(os, 'register_at_fork'): # not on Windows
    os.register_at_fork(after_in_child=Directory._after_fork_in_child)

#!/usr/bin/env python

import csv
import re
import sqlite3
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

    # the longer variant goes first
    VARIANT_RE_STR = '|'.join(
        re.escape(variant)
        for variant in sorted(_variant_standard_map, key=len, reverse=True)
    # it matches nothing if there is no variant
    ) or '(?!)'

    TO_REPLACE_RE = re.compile(VARIANT_RE_STR+r'''
        |
        [ 　,，~-]
        |
        [０-９]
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

    CHINESE_NUMERALS_SET = set('一二三四五六七八九十')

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
    def normalize(s):

        if isinstance(s, bytes):
            s = s.decode('utf-8')

        # e.g., 畓 is 隙 in 岡山區, but 沓 elsewhere
        area_variant_standard_map = {}
        compact_s = Address.SEPARATOR_RE.sub('', s)
        for area, variant_standard_map in _area_variants_map.items():
            if area in compact_s:
                area_variant_standard_map.update(variant_standard_map)

        def replace(m):

            found = m.group()

            if found in area_variant_standard_map:
                return area_variant_standard_map[found]

            if found in Address.TO_REPLACE_MAP:
                return Address.TO_REPLACE_MAP[found]

            # for '十' to '九十九'
            if found[0] in Address.CHINESE_NUMERALS_SET:
                if '十' in found:
                    # 十 is 10, 十一 is 11, 二十 is 20 and 二十一 is 21
                    tens, _, ones = found.partition('十')
                    return Address.TO_REPLACE_MAP.get(tens, '1')+Address.TO_REPLACE_MAP.get(ones, '0')
                # 二一 is 21
                return Address.TO_REPLACE_MAP[found[0]]+Address.TO_REPLACE_MAP[found[1]]

            return ''

        s = Address.DASH_SECTION_RE.sub('1', s)
        s = Address.TO_REPLACE_RE.sub(replace, s)
        s = Address.ZERO_LETTER_RE.sub(lambda m: '0'*len(m.group()), s)
        s = Address.LEADING_ZIPCODE_RE.sub('', s)
        s = Address.REPEATED_AREA_RE.sub('', s)
        s = Address.MALFORMED_NO_RE.sub('', s)
        s = Address.TEMPORARY_NO_RE.sub('', s)
        s = Address.ATTACHED_NO_RE.sub('之', s)
        s = Address.SUBNO_AFTER_NO_RE.sub(r'\1\2號', s)

        return s

    @staticmethod
    def tokenize(addr_str):
        # The - of a basement floor is added after the normalization, which
        # turns - into 之, so normalizing twice is harmless.
        addr_str = Address.NO_AFTER_FLOOR_RE.sub('', Address.normalize(addr_str))
        return Address.TOKEN_RE.findall(Address.BASEMENT_FLOOR_RE.sub('-', addr_str))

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

    def get_floor(self, start_idx):
        '''Get the floor written from the start index on; an address without
        a floor is on the 1st floor, as it is to the post office.'''

        for token in self.tokens[start_idx:]:
            if token[Address.UNIT] == '樓' and token[Address.NO]:
                return int(token[Address.NO])

        return 1

    def parse(self, idx):
        try:
            token = self.tokens[idx]
        except IndexError:
            return (0, 0)
        else:
            return (
                int(token[Address.NO]        or 0),
                int(token[Address.SUBNO][1:] or 0)
            )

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
    def part(rule_str, head_addr_str=''):

        rule_str = Address.normalize(rule_str)

        # The head address is kept as is; it may contain the characters which
        # look like the rule tokens, e.g., 十全二路.
        head_addr_str = Address.normalize(head_addr_str)
        if rule_str.startswith(head_addr_str):
            rule_str = rule_str[len(head_addr_str):]
        else:
            head_addr_str = ''

        # the number of the upper bound may be omitted, e.g., 7之1號至之10號
        rule_str = Rule.OMITTED_NO_RE.sub(r'\1\2\1', rule_str)

        # The floor condition has its own 以上, 以下 or 至.
        floor_range, rule_str = Rule.part_floor_range(rule_str)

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

        return (rule_tokens, floor_range, head_addr_str+addr_str)

    def __init__(self, rule_str, head_addr_str=''):
        self.rule_tokens, self.floor_range, addr_str = Rule.part(rule_str, head_addr_str)
        super().__init__(addr_str)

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

    def is_no_with_its_subno(self, his_token):
        my_token = self.tokens[-1]
        return (
            my_token[Address.NO] != '' and
            my_token[Address.SUBNO] == '' and
            my_token[Address.UNIT] == '號' and
            his_token[Address.NO] == my_token[Address.NO] and
            his_token[Address.SUBNO] != '' and
            his_token[Address.UNIT] == my_token[Address.UNIT]
        )

    def is_within_floor_range(self, floor):
        if self.floor_range is None:
            return True
        low, high = self.floor_range
        return (low is None or floor >= low) and (high is None or floor <= high)

    def has_bound(self):
        return self.get_last_pos() < len(self.tokens)-1

    def match(self, addr, strict=False):

        my_last_pos = self.get_last_pos()

        # tokens must be matched exactly

        if my_last_pos >= len(addr.tokens):
            return False

        i = my_last_pos
        while i >= 0:
            if self.tokens[i] != addr.tokens[i] and not (
                # A number without a rule token, e.g., 156號, covers its
                # sub-numbers, e.g., 156之7號. It doesn't in strict mode.
                not strict and
                not self.rule_tokens and
                i == my_last_pos and
                self.is_no_with_its_subno(addr.tokens[i])
            ):
                return False
            i -= 1

        # check the floor condition

        if not self.is_within_floor_range(addr.get_floor(my_last_pos+1)):
            return False

        # check the rule tokens

        his_no_pair = addr.parse(my_last_pos+1)
        if self.rule_tokens and his_no_pair == (0, 0):
            return False

        my_no_pair      = self.parse(-1)
        my_asst_no_pair = self.parse(-2)

        # An upper bound without a sub-number covers all of its sub-numbers,
        # e.g., 484之85號 is within 至484號; but 25之4號 isn't within 25之3號以下.
        # It doesn't in strict mode.
        is_within_my_no = his_no_pair <= my_no_pair or (
            not strict and
            my_no_pair[1] == 0 and his_no_pair[0] == my_no_pair[0]
        )

        for rt in self.rule_tokens:
            if (
                (rt == '單'         and not his_no_pair[0] & 1 == 1) or
                (rt == '雙'         and not his_no_pair[0] & 1 == 0) or
                (rt == '以上'       and not his_no_pair >= my_no_pair) or
                (rt == '以下'       and not is_within_my_no) or
                (rt == '至'         and not (
                    my_asst_no_pair <= his_no_pair and is_within_my_no or
                    '含附號全' in self.rule_tokens and his_no_pair[0] == my_no_pair[0]
                )) or
                (rt == '含附號'     and not  his_no_pair[0] == my_no_pair[0]) or
                (rt == '附號全'     and not (his_no_pair[0] == my_no_pair[0] and his_no_pair[1] > 0)) or
                (rt == '及以上附號' and not (his_no_pair[0] == my_no_pair[0] and his_no_pair[1] >= my_no_pair[1])) or
                (rt == '含附號以下' and not (his_no_pair <= my_no_pair  or his_no_pair[0] == my_no_pair[0]))
            ):
                return False

        return True

    # the ranks of a match; the lower one goes first
    CLAIMS_SUBNO, MATCHED, WITHIN_UPPER_BOUND, WITHIN_NO = range(4)

    def match_rank(self, addr):

        if not self.match(addr):
            return None

        # An upper bound without a sub-number covers its sub-numbers. The one
        # of a range is an ordinary match, so the order of the CSV decides,
        # e.g., 106之1號 is within 100號至106號, not 106號至116號 which comes
        # later; but the one of 以下 is the last resort, e.g., 313之1號 is
        # within 單全, not 單313號以下. A number without a rule token goes
        # after it, e.g., 156之7號 is within 156號 only if no other rule
        # matches; 10之1號 is within 雙10號以下, not 10號.
        if not self.match(addr, strict=True):
            if '至' in self.rule_tokens:
                return Rule.MATCHED
            if not self.rule_tokens:
                return Rule.WITHIN_NO
            return Rule.WITHIN_UPPER_BOUND

        # The rule which names the sub-numbers of the number goes first, even
        # if it comes later, e.g., 118之1號 is within 118之1號至172號, not
        # 26之65號至118號.
        his_no_pair = addr.parse(self.get_last_pos()+1)
        names_subno = any('附號' in rt for rt in self.rule_tokens)
        if his_no_pair[1] and any(
            my_no_pair[0] == his_no_pair[0] and (my_no_pair[1] or names_subno)
            for my_no_pair in (self.parse(-1), self.parse(-2))
        ):
            return Rule.CLAIMS_SUBNO

        return Rule.MATCHED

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

    def __init__(self, db_path, keep_alive=False):
        self.db_path = db_path
        # It will always use a same connection if keep_alive is true.
        self.keep_alive = keep_alive
        self.conn = None
        self.cur = None

    def close(self):
        # It only matters if keep_alive is true; the connection is closed
        # after every call otherwise.
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def create_tables(self):

        self.cur.execute('''
            create table if not exists precise (
                addr_str text,
                rule_str text,
                zipcode  text,
                primary key (addr_str, rule_str)
            );
        ''')

        self.cur.execute('''
            create table if not exists gradual (
                addr_str text primary key,
                zipcode  text
            );
        ''')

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

    def put(self, head_addr_str, tail_rule_str, zipcode):

        addr = Address(head_addr_str)

        # (a, b, c)

        rule_str = head_addr_str+tail_rule_str
        is_new = self.put_precise(addr.flat(), rule_str, zipcode)

        # The post office gives several ZIP codes to a same rule. Its API gives
        # the smallest one of a single number, e.g., 大同路55號; otherwise the
        # first one is kept, unless load_override_csv changes it.
        if not is_new and Rule(rule_str, head_addr_str).is_single_no():
            self.cur.execute('''
                update precise
                set    zipcode = min(zipcode, ?)
                where  addr_str = ? and rule_str = ?;
            ''', (zipcode, addr.flat(), rule_str))

        # (a, b, c) -> (a,); (a, b); (a, b, c); (b,); (b, c); (c,)

        len_tokens = len(addr)
        for f in range(len_tokens):
            for l in range(f, len_tokens):
                self.put_gradual(
                    addr.flat(f, l+1),
                    zipcode
                )

        if len_tokens >= 3:
            # (a, b, c, d) -> (a, c)
            self.put_gradual(addr.pick_to_flat(0, 2), zipcode)

    def within_a_transaction(method):

        @wraps(method)
        def method_wrapper(self, *args, **kargs):

            if not self.keep_alive or self.conn is None:
                self.conn = sqlite3.connect(self.db_path)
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
                if not self.keep_alive:
                    self.conn.close()

            return retval

        return method_wrapper

    @within_a_transaction
    def load_chp_csv(self, chp_csv_lines):

        self.create_tables()

        lines_iter = iter(chp_csv_lines)
        next(lines_iter)

        for row in csv.reader(lines_iter):

            self.put(
                ''.join(row[1:-1]),
                row[-1],
                row[0],
            )

    @within_a_transaction
    def load_override_csv(self, override_csv_lines):
        '''Change the ZIP codes of the rules which are already loaded. The
        columns are the same as the ones of load_chp_csv. A rule which isn't
        loaded raises ValueError.'''

        lines_iter = iter(override_csv_lines)
        next(lines_iter)

        for row in csv.reader(lines_iter):

            head_addr_str = ''.join(row[1:-1])
            self.cur.execute('''
                update precise
                set    zipcode = ?
                where  addr_str = ? and rule_str = ?;
            ''', (row[0], Address(head_addr_str).flat(), head_addr_str+row[-1]))

            if self.cur.rowcount != 1:
                raise ValueError(f'no such rule to override: {row!r}')

    def get_rule_str_zipcode_pairs(self, addr_str):

        self.cur.execute('''
            select   rule_str, zipcode
            from     precise
            where    addr_str = ?
            -- The rules may overlap; keep them in the order of the CSV.
            order by rowid;
        ''', (addr_str,))

        return self.cur.fetchall()

    def get_gradual_zipcode(self, addr_str):

        self.cur.execute('''
            select zipcode
            from   gradual
            where  addr_str = ?;
        ''', (addr_str,))

        row = self.cur.fetchone()
        return row and row[0] or None

    # the number of a 鄰, which may follow a village written without its 村 or
    # 里, e.g., 達卡努瓦3鄰
    NEIGHBORHOOD_NO_RE = re.compile(r'[\d一二三四五六七八九十]+$')

    def get_unnumbered_lane_tokens_list(self, tokens):
        '''List the tokens with a numbered lane name which isn't in the
        directory, e.g., 邱厝北1巷, turned into the lane name without the
        number, e.g., 邱厝北巷.'''

        tokens_list = []
        for k in range(len(tokens)-1):
            token, next_token = tokens[k], tokens[k+1]
            if (
                token[Address.NAME] and not token[Address.UNIT] and
                next_token[Address.NO] and not next_token[Address.SUBNO] and
                next_token[Address.UNIT] == '巷' and
                # e.g., 復興3巷 is in the directory, so it isn't 復興巷, even
                # if there is a 村 or 里 before it
                not any(
                    self.get_rule_str_zipcode_pairs(
                        ''.join(''.join(t) for t in lane_tokens[f:])
                    )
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
                village[Address.NAME]
            ):
                continue

            is_too_short = (
                village[Address.UNIT] in ('村', '里') and
                len(village[Address.NAME]) == 1
            )
            village_str = ''.join(village)
            rest_str = ''.join(''.join(token) for token in tokens[k:])

            if (
                # e.g., 頂街 and 里1鄰, or 大里 and 里1鄰
                rest[Address.NAME][:1] in ('村', '里') and (
                    is_too_short or
                    village[Address.UNIT] in ('街', '路', '段', '巷', '弄', '鄉', '鎮', '市')
                )
            ):
                len_rest_of_village = 1
            elif (
                # e.g., 五里 and 林里, but not 大里 and 路中里 of 大里路中里巷
                is_too_short and
                village_str not in ('東村', '西村') and
                rest[Address.UNIT] in ('村', '里') and
                rest[Address.NAME][:1] not in tuple('街路段巷弄')
            ):
                len_rest_of_village = len(''.join(rest))
            else:
                continue

            village_str += rest_str[:len_rest_of_village]
            if len(village_str) > Directory.MAX_VILLAGE_LEN:
                continue

            return (
                tokens[:k-1]+
                [('', '', village_str[:-1], village_str[-1])]+
                Address.TOKEN_RE.findall(rest_str[len_rest_of_village:])
            )

        return tokens

    @within_a_transaction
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
                return bool(self.get_rule_str_zipcode_pairs(
                    ''.join(''.join(t) for t in area_tokens+road_tokens)
                ))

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
            if self.get_rule_str_zipcode_pairs(
                ''.join(''.join(t) for t in tokens[:end])
            ):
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

        for k in range(len(tokens)-1):
            token, next_token = tokens[k], tokens[k+1]
            if not (
                token[Address.NAME] and not token[Address.UNIT] and
                next_token[Address.NO] and next_token[Address.UNIT] == '號'
            ):
                continue

            area_tokens = [t for t in tokens[:k] if t[Address.UNIT] not in ('村', '里')]

            # A place in the directory, e.g., 福星 of 福星街, has its own rules.
            if self.get_rule_str_zipcode_pairs(
                ''.join(''.join(t) for t in area_tokens+[token])
            ):
                continue

            zipcodes = set()
            for unit in Directory.ROAD_OF_PLACE_UNITS:
                road_addr_str = ''.join(
                    ''.join(t) for t in area_tokens+[('', '', token[Address.NAME], unit)]
                )
                for rule_str, rule_zipcode in self.get_rule_str_zipcode_pairs(road_addr_str):
                    rule = Rule(rule_str, road_addr_str)
                    if rule.rule_tokens and not rule.is_of_a_no():
                        zipcodes.add(rule_zipcode)

            if len(zipcodes) == 1:
                return zipcodes.pop()

        return None

    def get_named_part_zipcode(self, addr, head_addr_str, rzpairs):
        '''Get the common part of the ZIP codes of the rules which cover the
        numbers right after the head address, e.g., 仁德路單3號至181巷, if a
        named part follows the head address, e.g., 仁德路六六東1巷.'''

        len_head_tokens = len(Address(head_addr_str))
        if len_head_tokens >= len(addr) or addr.parse(len_head_tokens) != (0, 0):
            return None

        rule_zipcode_pairs = [
            (Rule(rule_str, head_addr_str), zipcode) for rule_str, zipcode in rzpairs
        ]

        # 全 covers what the other rules, which are about the numbers, don't,
        # e.g., 球場路文中巷 is within 球場路全, not 球場路單185號至199號.
        whole_zipcodes = {
            zipcode for rule, zipcode in rule_zipcode_pairs
            if (
                rule.rule_tokens == {'全'} and
                rule.floor_range is None and
                rule.get_last_pos() == len_head_tokens-1
            )
        }
        if len(whole_zipcodes) == 1:
            return whole_zipcodes.pop()

        common_zipcode = None
        for rule, zipcode in rule_zipcode_pairs:
            # A rule of a number, e.g., 60號 or 1附號, is of a building or so;
            # it doesn't cover a named part.
            if (
                rule.rule_tokens and
                not rule.is_of_a_no() and
                rule.get_last_pos() == len_head_tokens-1
            ):
                common_zipcode = Directory.get_common_part(common_zipcode, zipcode)

        return common_zipcode

    def find_tokens(self, tokens):

        addr = Address('')
        addr.tokens = list(tokens)

        len_addr_tokens = len(addr.tokens)

        # find the longest head address which doesn't end with a number
        start_len = len_addr_tokens
        while start_len >= 0:
            if addr.parse(start_len-1) == (0, 0):
                break
            start_len -= 1

        # The tokens after start_len are numbers, but they may still be a part
        # of the head address, e.g., 鼎金六巷.
        for i in range(len_addr_tokens, 0, -1):

            addr_str = addr.flat(i)
            head_addr_str = addr_str

            rzpairs = self.get_rule_str_zipcode_pairs(addr_str)

            # for handling insignificant tokens and redundant unit
            if (
                # It only runs once, and must be the first iteration.
                i == start_len and
                len_addr_tokens >= 4 and
                addr.tokens[2][Address.UNIT] in '村里' and
                not rzpairs
            ):

                if addr.tokens[3][Address.UNIT] == '號' and not (
                    # 三號路 is tokenized as 3號 and 路; its 3號 isn't a house
                    # number
                    len_addr_tokens >= 5 and
                    addr.tokens[4][Address.NAME][:1] in ('路', '街', '巷')
                ):
                    # empty the redundant unit in the token
                    addr.tokens[2] = ('', '', addr.tokens[2][Address.NAME], '')
                else:
                    # delete insignificant token (whose unit is 村 or 里)
                    del addr.tokens[2]

                # the longest head address goes first, e.g., 東一巷
                for j in range(len(addr.tokens), 2, -1):
                    head_addr_str = addr.flat(j)
                    rzpairs = self.get_rule_str_zipcode_pairs(head_addr_str)
                    if rzpairs:
                        break

            if rzpairs:
                ranked_zipcodes = []
                for rule_str, zipcode in rzpairs:
                    rule = Rule(rule_str, head_addr_str)
                    rank = rule.match_rank(addr)
                    if rank is not None:
                        ranked_zipcodes.append(((
                            max(rank, Rule.MATCHED),
                            -rule.get_last_pos(),
                            rank,
                            not rule.has_bound(),
                        ), zipcode))
                # A sub-number within 以下 only, or then within a number
                # without a rule token only, is the last resort. Otherwise
                # the rule which matches more tokens exactly goes first, e.g.,
                # 150之41巷全 is more specific than 150之41號至150之58號; then
                # the rule which names the sub-number; and the rule without a
                # bound, e.g., 單全, goes after the rules with a bound.
                # Otherwise the order of the CSV is kept, which min() keeps
                # for equal keys.
                if ranked_zipcodes:
                    return min(ranked_zipcodes, key=lambda pair: pair[0])[1]

                # No rule matches a named part after the head address, e.g.,
                # 仁德路六六東1巷; it is within the ranges of the head address.
                named_part_zipcode = self.get_named_part_zipcode(addr, head_addr_str, rzpairs)
                if named_part_zipcode and len(named_part_zipcode) > len(
                    self.get_gradual_zipcode(head_addr_str) or ''
                ):
                    return named_part_zipcode

            # A head address ends with a number, e.g., 鼎金六巷, is trusted
            # only if it has its own rules; 中山東路一段276巷 may just be
            # a part of 中山東路一段276巷中興二村.
            if i > start_len and not rzpairs:
                continue

            # If the 村 or 里 was deleted, the head address without it which has
            # rules goes first, e.g., 下橋6巷 of 樹義里下橋6巷 without a number.
            gzipcode = (
                rzpairs and self.get_gradual_zipcode(head_addr_str) or
                self.get_gradual_zipcode(addr_str)
            )
            if gzipcode:
                return gzipcode

        return ''

#!/usr/bin/env python

import io
import os
import sys
from zipcodetw.util import Address

def test_address_init():

    expected_tokens = [('', '', '臺北', '市'), ('', '', '大安', '區'), ('', '', '市府', '路'), ('1', '', '', '號')]
    assert Address('臺北市大安區市府路1號').tokens == expected_tokens
    assert Address('臺北市大安區市府路1號').tokens == expected_tokens

def test_address_init_subno():

    expected_tokens = [('', '', '臺北', '市'), ('', '', '大安', '區'), ('', '', '市府', '路'), ('1', '之1', '', '號')]
    assert Address('臺北市大安區市府路1之1號').tokens == expected_tokens
    assert Address('臺北市大安區市府路1之1號').tokens == expected_tokens

def test_address_init_multi_level_subno():

    # Only the first level of the sub-number is kept; the deeper levels don't
    # appear in the directory of Chunghwa Post.

    expected_tokens = [('', '', '南投', '縣'), ('', '', '草屯', '鎮'), ('', '', '中正', '路'), ('254', '之85', '', '巷'), ('3', '', '', '弄'), ('2', '', '', '號')]
    assert Address('南投縣草屯鎮中正路254之85之11巷3弄2號').tokens == expected_tokens
    assert Address('南投縣草屯鎮中正路254-85-11巷3弄2號').tokens == expected_tokens
    assert Address('南投縣草屯鎮中正路254之85之11之7巷3弄2號').tokens == expected_tokens

    expected_tokens = [('', '', '南投', '縣'), ('', '', '草屯', '鎮'), ('', '', '中正', '路'), ('254', '之85', '', '號')]
    assert Address('南投縣草屯鎮中正路254之85之11號').tokens == expected_tokens
    assert Address('南投縣草屯鎮中正路254之85之11').tokens == [('', '', '南投', '縣'), ('', '', '草屯', '鎮'), ('', '', '中正', '路'), ('254', '之85', '', '')]

def test_address_init_tricky_input():

    assert Address('桃園縣中壢市普義').tokens == [('', '', '桃園', '縣'), ('', '', '中壢', '市'), ('', '', '普義', '')]
    assert Address('桃園縣中壢市普義10號').tokens == [('', '', '桃園', '縣'), ('', '', '中壢', '市'), ('', '', '普義', ''), ('10', '', '', '號')]

    assert Address('臺北市中山區敬業1路').tokens == [('', '', '臺北', '市'), ('', '', '中山', '區'), ('', '', '敬業1', '路')]
    assert Address('臺北市中山區敬業1路10號').tokens == [('', '', '臺北', '市'), ('', '', '中山', '區'), ('', '', '敬業1', '路'), ('10', '', '', '號')]

def test_address_init_normalization():

    expected_tokens = [('', '', '臺北', '市'), ('', '', '大安', '區'), ('', '', '市府', '路'), ('1', '之1', '', '號')]
    assert Address('臺北市大安區市府路1之1號').tokens == expected_tokens
    assert Address('台北市大安區市府路1之1號').tokens == expected_tokens
    assert Address('臺北市大安區市府路１之１號').tokens == expected_tokens
    assert Address('臺北市　大安區　市府路 1 之 1 號').tokens == expected_tokens
    assert Address('臺北市，大安區，市府路 1 之 1 號').tokens == expected_tokens
    assert Address('臺北市, 大安區, 市府路 1 之 1 號').tokens == expected_tokens
    assert Address('臺北市, 大安區, 市府路 1 - 1 號').tokens == expected_tokens

def test_address_init_normalization_chinese_number():

    assert Address.normalize('八德路') == '八德路'
    assert Address.normalize('三元街') == '三元街'

    assert Address.normalize('三號') == '3號'
    assert Address.normalize('十八號') == '18號'
    assert Address.normalize('三十八號') == '38號'

    assert Address.normalize('三段') == '3段'
    assert Address.normalize('十八路') == '18路'
    assert Address.normalize('三十八街') == '38街'

    # a multiple of ten
    assert Address.normalize('十號') == '10號'
    assert Address.normalize('二十巷') == '20巷'
    assert Address.normalize('130號十樓') == '130號10樓'
    assert Address.normalize('130號九十樓') == '130號90樓'

    assert Address.normalize('信義路一段') == '信義路1段'
    assert Address.normalize('敬業一路') == '敬業1路'
    assert Address.normalize('愛富三街') == '愛富3街'

def test_address_tokenize_area_name_with_unit_char():

    # The name of a district may contain a unit char, e.g., 前鎮區; it is still
    # one token, and so is the 鎮東 of 鎮東里 after it.
    assert Address.tokenize('高雄市前鎮區鎮東里6鄰鎮川三巷4號') == [
        ('', '', '高雄', '市'), ('', '', '前鎮', '區'), ('', '', '鎮東', '里'),
        ('', '', '6', '鄰'), ('', '', '鎮川', ''), ('3', '', '', '巷'), ('4', '', '', '號'),
    ]
    assert Address.tokenize('嘉義縣阿里山鄉') == [('', '', '嘉義', '縣'), ('', '', '阿里山', '鄉')]
    assert Address.tokenize('臺南市新市區') == [('', '', '臺南', '市'), ('', '', '新市', '區')]
    # the name is a district only if 區, 鄉 or 鎮 follows it
    assert ('', '', '平鎮', '區') not in Address.tokenize('桃園市平鎮路1號')

def test_address_tokenize_every_area_name():

    # every city and district of the post office is one token

    import csv
    from zipcodetw import _chp_csv_path

    with open(_chp_csv_path, encoding='utf-8', newline='') as f:
        rows = list(csv.reader(f))[1:]

    for name in sorted({name for row in rows for name in row[1:3]}):
        tokens = Address.tokenize(name)
        assert len(tokens) == 1, (name, tokens)
        # only 東, 西, 南, 北 and 中區 have a name of one char (issue #6)
        assert len(tokens[0][Address.NAME]) >= 2 or name in ('東區', '西區', '南區', '北區', '中區')

def test_address_flat():

    addr = Address('臺北市大安區市府路1之1號')
    assert addr.flat(1) == addr.flat(-3) == '臺北市'
    assert addr.flat(2) == addr.flat(-2) == '臺北市大安區'
    assert addr.flat(3) == addr.flat(-1) == '臺北市大安區市府路'
    assert addr.flat() == '臺北市大安區市府路1之1號'

def test_address_repr():

    repr_str = "Address('臺北市大安區市府路1號')"
    assert repr(Address('臺北市大安區市府路1號')) == repr_str
    assert repr(eval(repr_str)) == repr_str

from zipcodetw.util import Rule

def test_rule_init():

    rule = Rule('臺北市,中正區,八德路１段,全')
    assert rule.tokens == [('', '', '臺北', '市'), ('', '', '中正', '區'), ('', '', '八德', '路'), ('', '', '1', '段')]
    assert rule.rule_tokens == set(['全'])

    rule = Rule('臺北市,中正區,三元街,單全')
    assert rule.tokens == [('', '', '臺北', '市'), ('', '', '中正', '區'), ('', '', '三元', '街')]
    assert rule.rule_tokens == set(['單', '全'])

    rule = Rule('臺北市,中正區,三元街,雙  48號以下')
    assert rule.tokens == [('', '', '臺北', '市'), ('', '', '中正', '區'), ('', '', '三元', '街'), ('48', '', '', '號')]
    assert rule.rule_tokens == set(['雙', '以下'])

    rule = Rule('臺北市,中正區,大埔街,單  15號以上')
    assert rule.tokens == [('', '', '臺北', '市'), ('', '', '中正', '區'), ('', '', '大埔', '街'), ('15', '', '', '號')]
    assert rule.rule_tokens == set(['單', '以上'])

    rule = Rule('臺北市,中正區,中華路１段,單  25之   3號以下')
    assert rule.tokens == [('', '', '臺北', '市'), ('', '', '中正', '區'), ('', '', '中華', '路'), ('', '', '1', '段'), ('25', '之3', '', '號')]
    assert rule.rule_tokens == set(['單', '以下'])

    rule = Rule('臺北市,中正區,中華路１段,單  27號至  47號')
    assert rule.tokens == [('', '', '臺北', '市'), ('', '', '中正', '區'), ('', '', '中華', '路'), ('', '', '1', '段'), ('27', '', '', '號'), ('47', '', '', '號')]
    assert rule.rule_tokens == set(['單', '至'])

    rule = Rule('臺北市,中正區,仁愛路１段,連   2之   4號以上')
    assert rule.tokens == [('', '', '臺北', '市'), ('', '', '中正', '區'), ('', '', '仁愛', '路'), ('', '', '1', '段'), ('2', '之4', '', '號')]
    assert rule.rule_tokens == set([ '以上'])

    rule = Rule('臺北市,中正區,杭州南路１段,　  14號含附號')
    assert rule.tokens == [('', '', '臺北', '市'), ('', '', '中正', '區'), ('', '', '杭州南', '路'), ('', '', '1', '段'), ('14', '', '', '號')]
    assert rule.rule_tokens == set(['含附號'])

    rule = Rule('臺北市,大同區,哈密街,　  47附號全')
    assert rule.tokens == [('', '', '臺北', '市'), ('', '', '大同', '區'), ('', '', '哈密', '街'), ('47', '', '', '號')]
    assert rule.rule_tokens == set(['附號全'])

    rule = Rule('臺北市,大同區,哈密街,雙  68巷至  70號含附號全')
    assert rule.tokens == [('', '', '臺北', '市'), ('', '', '大同', '區'), ('', '', '哈密', '街'), ('68', '', '', '巷'), ('70', '', '', '號')]
    assert rule.rule_tokens == set(['雙', '至', '含附號全'])

    rule = Rule('桃園縣,中壢市,普義,連  49號含附號以下')
    assert rule.tokens == [('', '', '桃園', '縣'), ('', '', '中壢', '市'), ('', '', '普義', ''), ('49', '', '', '號')]
    assert rule.rule_tokens == set(['含附號以下'])

    rule = Rule('臺中市,西屯區,西屯路３段西平南巷,　   1之   3號及以上附號')
    assert rule.tokens == [('', '', '臺中', '市'), ('', '', '西屯', '區'), ('', '', '西屯', '路'), ('', '', '3', '段'), ('', '', '西平南', '巷'), ('1', '之3', '', '號')]
    assert rule.rule_tokens == set(['及以上附號'])

def test_rule_init_tricky_input():

    rule = Rule('新北市,中和區,連城路,雙 268之   1號以下')
    assert rule.tokens == [('', '', '新北', '市'), ('', '', '中和', '區'), ('', '', '連城', '路'), ('268', '之1', '', '號')]
    assert rule.rule_tokens == set(['雙', '以下'])

    rule = Rule('新北市,泰山區,全興路,全')
    assert rule.tokens == [('', '', '新北', '市'), ('', '', '泰山', '區'), ('', '', '全興', '路')]
    assert rule.rule_tokens == set(['全'])

def test_rule_repr():

    repr_str = "Rule('臺北市大安區市府路1號以上')"
    assert repr(Rule('臺北市大安區市府路1號以上')) == repr_str
    assert repr(eval(repr_str)) == repr_str

def test_rule_match():

    # standard address w/ standard rules

    addr = Address('臺北市大安區市府路5號')

    # 全單雙
    assert     Rule('臺北市大安區市府路全').match(addr)
    assert     Rule('臺北市大安區市府路單全').match(addr)
    assert not Rule('臺北市大安區市府路雙全').match(addr)

    # 以上 & 以下
    assert not Rule('臺北市大安區市府路6號以上').match(addr)
    assert     Rule('臺北市大安區市府路6號以下').match(addr)
    assert     Rule('臺北市大安區市府路5號以上').match(addr)
    assert     Rule('臺北市大安區市府路5號').match(addr)
    assert     Rule('臺北市大安區市府路5號以下').match(addr)
    assert     Rule('臺北市大安區市府路4號以上').match(addr)
    assert not Rule('臺北市大安區市府路4號以下').match(addr)

    # 至
    assert not Rule('臺北市大安區市府路1號至4號').match(addr)
    assert     Rule('臺北市大安區市府路1號至5號').match(addr)
    assert     Rule('臺北市大安區市府路5號至9號').match(addr)
    assert not Rule('臺北市大安區市府路6號至9號').match(addr)

    # 附號
    assert not Rule('臺北市大安區市府路6號及以上附號').match(addr)
    assert     Rule('臺北市大安區市府路6號含附號以下').match(addr)
    assert     Rule('臺北市大安區市府路5號及以上附號').match(addr)
    assert     Rule('臺北市大安區市府路5號含附號').match(addr)
    assert not Rule('臺北市大安區市府路5附號全').match(addr)
    assert     Rule('臺北市大安區市府路5號含附號以下').match(addr)
    assert not Rule('臺北市大安區市府路4號及以上附號').match(addr)
    assert not Rule('臺北市大安區市府路4號含附號以下').match(addr)

    # 單雙 x 以上, 至, 以下
    assert     Rule('臺北市大安區市府路單5號以上').match(addr)
    assert not Rule('臺北市大安區市府路雙5號以上').match(addr)
    assert     Rule('臺北市大安區市府路單1號至5號').match(addr)
    assert not Rule('臺北市大安區市府路雙1號至5號').match(addr)
    assert     Rule('臺北市大安區市府路單5號至9號').match(addr)
    assert not Rule('臺北市大安區市府路雙5號至9號').match(addr)
    assert     Rule('臺北市大安區市府路單5號以下').match(addr)
    assert not Rule('臺北市大安區市府路雙5號以下').match(addr)

def test_rule_match_gradual_address():

    # standard rule w/ gradual addresses

    rule = Rule('臺北市中正區丹陽街全')
    assert not rule.match(Address('臺北市'))
    assert not rule.match(Address('臺北市中正區'))
    assert not rule.match(Address('臺北市中正區仁愛路１段'))
    assert not rule.match(Address('臺北市中正區仁愛路１段1號'))

    rule = Rule('臺北市,中正區,仁愛路１段,　   1號')
    assert not rule.match(Address('臺北市'))
    assert not rule.match(Address('臺北市中正區'))
    assert not rule.match(Address('臺北市中正區仁愛路１段'))
    assert     rule.match(Address('臺北市中正區仁愛路１段1號'))

def test_rule_match_rule_all():

    # Be careful of the 全! It will bite you!

    rule = Rule('臺北市,中正區,八德路１段,全')
    assert     rule.match(Address('臺北市中正區八德路１段1號'))
    assert     rule.match(Address('臺北市中正區八德路１段9號'))
    assert not rule.match(Address('臺北市中正區八德路２段1號'))
    assert not rule.match(Address('臺北市中正區八德路２段9號'))

    rule = Rule('臺北市,中正區,三元街,單全')
    assert     rule.match(Address('臺北市中正區三元街1號'))
    assert not rule.match(Address('臺北市中正區三元街2號'))
    assert not rule.match(Address('臺北市中正區大埔街1號'))

    rule = Rule('臺北市,大同區,哈密街,　  45巷全')
    assert     rule.match(Address('臺北市大同區哈密街45巷1號'))
    assert     rule.match(Address('臺北市大同區哈密街45巷9號'))
    assert not rule.match(Address('臺北市大同區哈密街46巷1號'))
    assert not rule.match(Address('臺北市大同區哈密街46巷9號'))

def test_rule_match_tricky_input():

    # The address matched by it must have a even number.
    rule  = Rule('信義路一段雙全')

    addr1 = Address('信義路一段')
    addr2 = Address('信義路一段1號')
    addr3 = Address('信義路一段2號')

    assert not rule.match(addr1)
    assert not rule.match(addr2)
    assert     rule.match(addr3)

def test_rule_match_subno():

    rule = Rule('臺北市,中正區,杭州南路１段,　  14號含附號')
    assert not rule.match(Address('臺北市中正區杭州南路1段13號'))
    assert not rule.match(Address('臺北市中正區杭州南路1段13-1號'))
    assert     rule.match(Address('臺北市中正區杭州南路1段14號'))
    assert     rule.match(Address('臺北市中正區杭州南路1段14-1號'))
    assert not rule.match(Address('臺北市中正區杭州南路1段15號'))
    assert not rule.match(Address('臺北市中正區杭州南路1段15-1號'))

    rule = Rule('臺北市,大同區,哈密街,　  47附號全')
    assert not rule.match(Address('臺北市大同區哈密街46號'))
    assert not rule.match(Address('臺北市大同區哈密街46-1號'))
    assert not rule.match(Address('臺北市大同區哈密街47號'))
    assert     rule.match(Address('臺北市大同區哈密街47-1號'))
    assert not rule.match(Address('臺北市大同區哈密街48號'))
    assert not rule.match(Address('臺北市大同區哈密街48-1號'))

    rule = Rule('臺北市,大同區,哈密街,雙  68巷至  70號含附號全')
    assert not rule.match(Address('臺北市大同區哈密街66號'))
    assert not rule.match(Address('臺北市大同區哈密街66-1巷'))
    assert not rule.match(Address('臺北市大同區哈密街67號'))
    assert not rule.match(Address('臺北市大同區哈密街67-1巷'))
    assert     rule.match(Address('臺北市大同區哈密街68巷'))
    assert     rule.match(Address('臺北市大同區哈密街68-1號'))
    assert not rule.match(Address('臺北市大同區哈密街69號'))
    assert not rule.match(Address('臺北市大同區哈密街69-1巷'))
    assert     rule.match(Address('臺北市大同區哈密街70號'))
    assert     rule.match(Address('臺北市大同區哈密街70-1號'))
    assert not rule.match(Address('臺北市大同區哈密街71號'))
    assert not rule.match(Address('臺北市大同區哈密街71-1號'))

    rule = Rule('桃園縣,中壢市,普義,連  49號含附號以下')
    assert     rule.match(Address('桃園縣中壢市普義48號'))
    assert     rule.match(Address('桃園縣中壢市普義48-1號'))
    assert     rule.match(Address('桃園縣中壢市普義49號'))
    assert     rule.match(Address('桃園縣中壢市普義49-1號'))
    assert not rule.match(Address('桃園縣中壢市普義50號'))
    assert not rule.match(Address('桃園縣中壢市普義50-1號'))

    rule = Rule('臺中市,西屯區,西屯路３段西平南巷,　   2之   3號及以上附號')
    assert not rule.match(Address('臺中市西屯區西屯路3段西平南巷1號'))
    assert not rule.match(Address('臺中市西屯區西屯路3段西平南巷1-1號'))
    assert not rule.match(Address('臺中市西屯區西屯路3段西平南巷2號'))
    assert not rule.match(Address('臺中市西屯區西屯路3段西平南巷2-2號'))
    assert     rule.match(Address('臺中市西屯區西屯路3段西平南巷2-3號'))
    assert     rule.match(Address('臺中市西屯區西屯路3段西平南巷2-4號'))
    # 及以上附號 only covers the sub-numbers of the same number
    assert not rule.match(Address('臺中市西屯區西屯路3段西平南巷3號'))
    assert not rule.match(Address('臺中市西屯區西屯路3段西平南巷3-1號'))
    assert not rule.match(Address('臺中市西屯區西屯路3段西平南巷4號'))
    assert not rule.match(Address('臺中市西屯區西屯路3段西平南巷4-1號'))

def test_rule_match_multi_level_subno():

    rule = Rule('南投縣草屯鎮中正路連 234號至 484號')
    assert     rule.match(Address('南投縣草屯鎮中正路254之85之11巷3弄2號'))
    assert     rule.match(Address('南投縣草屯鎮中正路400之85之11巷3弄2號'))
    assert not rule.match(Address('南投縣草屯鎮中正路233之85之11巷3弄2號'))
    assert not rule.match(Address('南投縣草屯鎮中正路485之85之11巷3弄2號'))

def test_rule_match_subno_within_upper_bound():

    # An upper bound without a sub-number covers all of its sub-numbers.

    rule = Rule('南投縣草屯鎮中正路連 234號至 484號')
    assert not rule.match(Address('南投縣草屯鎮中正路233之85號'))
    assert     rule.match(Address('南投縣草屯鎮中正路234之85號'))
    assert     rule.match(Address('南投縣草屯鎮中正路484號'))
    assert     rule.match(Address('南投縣草屯鎮中正路484之85號'))
    assert     rule.match(Address('南投縣草屯鎮中正路484之85之11巷3弄2號'))
    assert not rule.match(Address('南投縣草屯鎮中正路485號'))
    assert not rule.match(Address('南投縣草屯鎮中正路485之85號'))

    rule = Rule('臺北市中山區一江街單  19號以下')
    assert     rule.match(Address('臺北市中山區一江街19號'))
    assert     rule.match(Address('臺北市中山區一江街19之1號'))
    assert not rule.match(Address('臺北市中山區一江街20之1號'))
    assert not rule.match(Address('臺北市中山區一江街21之1號'))

    # But an upper bound with a sub-number is still exact.

    rule = Rule('臺北市中正區中華路１段單  25之   3號以下')
    assert     rule.match(Address('臺北市中正區中華路1段25之3號'))
    assert not rule.match(Address('臺北市中正區中華路1段25之4號'))

    rule = Rule('臺北市松山區八德路二段連 342號至 342之   1號')
    assert     rule.match(Address('臺北市松山區八德路二段342之1號'))
    assert not rule.match(Address('臺北市松山區八德路二段342之2號'))

def test_rule_match_strict():

    # In strict mode, an upper bound doesn't cover its sub-numbers.

    rule = Rule('南投縣竹山鎮鯉南路雙  26之  65號至 118號')
    assert     rule.match(Address('南投縣竹山鎮鯉南路118號'), strict=True)
    assert not rule.match(Address('南投縣竹山鎮鯉南路118之33號'), strict=True)
    assert     rule.match(Address('南投縣竹山鎮鯉南路118之33號'))

    rule = Rule('臺北市中山區一江街單  19號以下')
    assert     rule.match(Address('臺北市中山區一江街19號'), strict=True)
    assert not rule.match(Address('臺北市中山區一江街19之1號'), strict=True)
    assert     rule.match(Address('臺北市中山區一江街19之1號'))

from zipcodetw.util import Directory

class TestDirectory:

    def setup_method(self):

        chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
10058,臺北市,中正區,八德路１段,全
10079,臺北市,中正區,三元街,單全
10070,臺北市,中正區,三元街,雙  48號以下
10079,臺北市,中正區,三元街,雙  50號以上
10068,臺北市,中正區,大埔街,單  15號以上
10068,臺北市,中正區,大埔街,雙  36號以上
10051,臺北市,中正區,中山北路１段,單   3號以下
10041,臺北市,中正區,中山北路１段,雙  48號以下
10051,臺北市,中正區,中山南路,單   5號以下
10041,臺北市,中正區,中山南路,雙  18號以下
10002,臺北市,中正區,中山南路,　   7號
10051,臺北市,中正區,中山南路,　   9號
10048,臺北市,中正區,中山南路,單  11號以上
10001,臺北市,中正區,中山南路,　  20號
10043,臺北市,中正區,中華路１段,單  25之   3號以下
10042,臺北市,中正區,中華路１段,單  27號至  47號
10010,臺北市,中正區,中華路１段,　  49號
10042,臺北市,中正區,中華路１段,單  51號以上
10065,臺北市,中正區,中華路２段,單  79號以下
10066,臺北市,中正區,中華路２段,單  81號至 101號
10068,臺北市,中正區,中華路２段,單 103號至 193號
10069,臺北市,中正區,中華路２段,單 195號至 315號
10067,臺北市,中正區,中華路２段,單 317號至 417號
10072,臺北市,中正區,中華路２段,單 419號以上
10055,臺北市,中正區,丹陽街,全
10051,臺北市,中正區,仁愛路１段,　   1號
10052,臺北市,中正區,仁愛路１段,連   2之   4號以上
10055,臺北市,中正區,仁愛路２段,單  37號以下
10060,臺北市,中正區,仁愛路２段,雙  48號以下
10056,臺北市,中正區,仁愛路２段,單  39號至  49號
10056,臺北市,中正區,仁愛路２段,雙  48之   1號至  64號
10062,臺北市,中正區,仁愛路２段,單  51號以上
10063,臺北市,中正區,仁愛路２段,雙  66號以上
20201,基隆市,中正區,義一路,　   1號
20241,基隆市,中正區,義一路,連   2號以上
20250,基隆市,中正區,義二路,全
20241,基隆市,中正區,義三路,單全
20248,基隆市,中正區,漁港一街,全
20249,基隆市,中正區,漁港二街,全
20249,基隆市,中正區,漁港三街,全
20249,基隆市,中正區,調和街,全
20248,基隆市,中正區,環港街,全
20243,基隆市,中正區,豐稔街,全
20249,基隆市,中正區,觀海街,全
36046,苗栗縣,苗栗市,大埔街,全
81245,高雄市,小港區,豐田街,全
81245,高雄市,小港區,豐登街,全
81245,高雄市,小港區,豐善街,全
81245,高雄市,小港區,豐街,全
81245,高雄市,小港區,豐點街,全
81257,高雄市,小港區,寶山街,全
81362,高雄市,左營區,大中一路,單 331號以上
81362,高雄市,左營區,大中一路,雙 386號以上
81362,高雄市,左營區,大中二路,單 241號以下
81368,高雄市,左營區,大中二路,雙 200號以下
81369,高雄市,左營區,大中二路,雙 202號至 698號
81369,高雄市,左營區,大中二路,單 243號至 479號
81365,高雄市,左營區,大中二路,單 481號以上
81354,高雄市,左營區,大中二路,雙 700號以上
81357,高雄市,左營區,大順一路,單  91號至  95號
81357,高雄市,左營區,大順一路,雙  96號至 568號
81357,高雄市,左營區,大順一路,單 201號至 389巷''')

        self.dir_ = Directory(':memory:', keep_alive=True)
        self.dir_.load_chp_csv(chp_csv_lines)

    def teardown_method(self):
        self.dir_.close()

    def test_find(self):

        # It retuns a partial zipcode when the address doesn't match any rule in
        # our directory.

        # 10043,臺北市,中正區,中華路１段,單  25之   3號以下
        assert self.dir_.find('臺北市中正區中華路１段25號') == '10043'
        assert self.dir_.find('臺北市中正區中華路１段25-2號') == '10043'
        assert self.dir_.find('臺北市中正區中華路１段25-3號') == '10043'
        assert self.dir_.find('臺北市中正區中華路１段25-4號') == '100'
        assert self.dir_.find('臺北市中正區中華路１段26號') == '100'

        # 10042,臺北市,中正區,中華路１段,單  27號至  47號
        assert self.dir_.find('臺北市中正區中華路１段25號') == '10043'
        assert self.dir_.find('臺北市中正區中華路１段26號') == '100'
        assert self.dir_.find('臺北市中正區中華路１段27號') == '10042'
        assert self.dir_.find('臺北市中正區中華路１段28號') == '100'
        assert self.dir_.find('臺北市中正區中華路１段29號') == '10042'
        assert self.dir_.find('臺北市中正區中華路１段45號') == '10042'
        assert self.dir_.find('臺北市中正區中華路１段46號') == '100'
        assert self.dir_.find('臺北市中正區中華路１段47號') == '10042'
        assert self.dir_.find('臺北市中正區中華路１段48號') == '100'
        assert self.dir_.find('臺北市中正區中華路１段49號') == '10010'

        # 10010,臺北市,中正區,中華路１段,　  49號
        assert self.dir_.find('臺北市中正區中華路１段48號') == '100'
        assert self.dir_.find('臺北市中正區中華路１段49號') == '10010'
        assert self.dir_.find('臺北市中正區中華路１段50號') == '100'

        # 10042,臺北市,中正區,中華路１段,單  51號以上
        assert self.dir_.find('臺北市中正區中華路１段49號') == '10010'
        assert self.dir_.find('臺北市中正區中華路１段50號') == '100'
        assert self.dir_.find('臺北市中正區中華路１段51號') == '10042'
        assert self.dir_.find('臺北市中正區中華路１段52號') == '100'
        assert self.dir_.find('臺北市中正區中華路１段53號') == '10042'

    def test_find_gradually(self):

        assert self.dir_.find('臺北市') == '100'
        assert self.dir_.find('臺北市中正區') == '100'
        assert self.dir_.find('臺北市中正區仁愛路１段') == '1005'
        assert self.dir_.find('臺北市中正區仁愛路１段1號') == '10051'

    def test_find_middle_token(self):

        assert self.dir_.find('左營區') == '813'
        assert self.dir_.find('大中一路') == '81362'
        assert self.dir_.find('大中二路') == '813'
        assert self.dir_.find('左營區大中一路') == '81362'
        assert self.dir_.find('左營區大中二路') == '813'

        assert self.dir_.find('小港區') == '812'
        assert self.dir_.find('豐街') == '81245'
        assert self.dir_.find('小港區豐街') == '81245'

        assert self.dir_.find('中正區') == ''

        assert self.dir_.find('大埔街') == ''
        assert self.dir_.find('台北市大埔街') == '10068'
        assert self.dir_.find('苗栗縣大埔街') == '36046'

def test_find_multi_level_subno():

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
542024,南投縣,草屯鎮,中正路,連 130號至 233號
542023,南投縣,草屯鎮,中正路,連 234號至 484號
542021,南投縣,草屯鎮,中正路,連 485號至 601號
542023,南投縣,草屯鎮,中正路南埔巷,全''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        assert dir_.find('南投縣草屯鎮南埔里21鄰中正路254之85之11巷3弄2號') == '542023'
        assert dir_.find('南投縣草屯鎮中正路254之85之11巷3弄2號') == '542023'
        assert dir_.find('南投縣草屯鎮中正路254-85-11巷3弄2號') == '542023'
        assert dir_.find('南投縣草屯鎮中正路200之85之11巷3弄2號') == '542024'
        assert dir_.find('南投縣草屯鎮中正路485之85之11巷3弄2號') == '542021'
        assert dir_.find('南投縣草屯鎮中正路233之85號') == '542024'
        assert dir_.find('南投縣草屯鎮中正路484之85號') == '542023'
        assert dir_.find('南投縣草屯鎮中正路484之85之11巷3弄2號') == '542023'
    finally:
        dir_.close()

def test_find_subno_claimed_by_another_rule():

    # The sub-numbers of an upper bound belong to the rule which claims them
    # explicitly, even if it comes later.

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
557006,南投縣,竹山鎮,鯉南路,雙  26之  60號以下
557005,南投縣,竹山鎮,鯉南路,雙  26之  65號至 118號
557007,南投縣,竹山鎮,鯉南路,雙 118之   1號至 172號
557011,南投縣,竹山鎮,鯉南路,雙 174號以上''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        assert dir_.find('南投縣竹山鎮鯉南路118號') == '557005'
        assert dir_.find('南投縣竹山鎮鯉南路118之1號') == '557007'
        assert dir_.find('南投縣竹山鎮鯉南路118之33號') == '557007'
        assert dir_.find('南投縣竹山鎮德興里5鄰鯉南路118之33之1號') == '557007'
        assert dir_.find('南投縣竹山鎮鯉南路120號') == '557007'
        # no rule claims the sub-numbers of 172號
        assert dir_.find('南投縣竹山鎮鯉南路172之1號') == '557007'
        assert dir_.find('南投縣竹山鎮鯉南路174之1號') == '557011'
    finally:
        dir_.close()

def test_rule_match_omitted_upper_bound_no():

    # The number of the upper bound is omitted, e.g., 7之1號至之10號 means
    # 7之1號至7之10號.

    rule = Rule('南投縣集集鎮玉映巷7之   1號至之  10號')
    assert rule.rule_tokens == set(['至'])
    assert rule.tokens[-2:] == [('7', '之1', '', '號'), ('7', '之10', '', '號')]

    assert not rule.match(Address('南投縣集集鎮玉映巷7號'))
    assert     rule.match(Address('南投縣集集鎮玉映巷7之1號'))
    assert     rule.match(Address('南投縣集集鎮玉映巷7之3號'), strict=True)
    assert     rule.match(Address('南投縣集集鎮玉映巷7之10號'))
    assert not rule.match(Address('南投縣集集鎮玉映巷7之11號'))
    assert not rule.match(Address('南投縣集集鎮玉映巷9之3號'))

def test_find_omitted_upper_bound_no():

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
552001,南投縣,集集鎮,玉映巷,單   7號以下
552004,南投縣,集集鎮,玉映巷,7之   1號至之  10號
552001,南投縣,集集鎮,玉映巷,單   9號至  29號
552001,南投縣,集集鎮,玉映巷,雙  10號以下''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        assert dir_.find('南投縣集集鎮玉映巷7號') == '552001'
        assert dir_.find('南投縣集集鎮玉映里7鄰玉映巷7之3號') == '552004'
        assert dir_.find('南投縣集集鎮玉映巷7之10號') == '552004'
        # no rule claims the sub-numbers after 7之10號
        assert dir_.find('南投縣集集鎮玉映巷7之11號') == '552001'
    finally:
        dir_.close()

def test_rule_init_rule_token_in_head():

    # The 全 of 十全二路 isn't a rule token if the head address is given.

    rule = Rule('高雄市,三民區,十全二路,雙 188號以上', '高雄市,三民區,十全二路')
    assert rule.rule_tokens == set(['雙', '以上'])
    assert rule.tokens == [('', '', '高雄', '市'), ('', '', '三民', '區'), ('', '', '十全2', '路'), ('188', '', '', '號')]

    rule = Rule('桃園市,桃園區,大連二街,連 100號以上', '桃園市,桃園區,大連二街')
    assert rule.rule_tokens == set(['以上'])
    assert rule.tokens == [('', '', '桃園', '市'), ('', '', '桃園', '區'), ('', '', '大連2', '街'), ('100', '', '', '號')]

    rule = Rule('臺北市,北投區,雙全街,全', '臺北市,北投區,雙全街')
    assert rule.rule_tokens == set(['全'])
    assert rule.tokens == [('', '', '臺北', '市'), ('', '', '北投', '區'), ('', '', '雙全', '街')]

    # the head address which isn't the head is ignored
    rule = Rule('臺北市,中正區,三元街,單全', '臺北市,大安區')
    assert rule.rule_tokens == set(['單', '全'])
    assert rule.tokens == [('', '', '臺北', '市'), ('', '', '中正', '區'), ('', '', '三元', '街')]

def test_find_rule_token_in_head():

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
807335,高雄市,三民區,十全二路,單 317號至 331號
807337,高雄市,三民區,十全二路,318之   2號至之   7號
807043,高雄市,三民區,十全二路,雙 188號以上
807378,高雄市,三民區,十全三路,全
112025,臺北市,北投區,雙全街,全''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        assert dir_.find('高雄市三民區十全二路319號') == '807335'
        assert dir_.find('高雄市三民區十全二路318之2號') == '807337'
        assert dir_.find('高雄市三民區十全二路200號') == '807043'
        assert dir_.find('高雄市三民區十全三路1號') == '807378'
        assert dir_.find('臺北市北投區雙全街1號') == '112025'
    finally:
        dir_.close()

def test_find_more_specific_rule_first():

    # 150之41巷 is a lane, not the number 150之41號; the rule which matches
    # the lane exactly wins.

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
407001,臺中市,西屯區,西屯路三段,150之  31號至之  40號
407001,臺中市,西屯區,西屯路三段,150之  41號至之  58號
407007,臺中市,西屯區,西屯路三段,150之 41巷全''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        assert dir_.find('臺中市西屯區西屯路三段150之41巷1號') == '407007'
        assert dir_.find('臺中市西屯區西屯路三段150之41號') == '407001'
        assert dir_.find('臺中市西屯區西屯路三段150之58號') == '407001'
    finally:
        dir_.close()

def test_find_numbered_lane_name():

    # 鼎金六巷 is the name of a lane, not the 6巷 of 鼎金.

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
807077,高雄市,三民區,鼎金一巷,15之   1號至之   5號
807076,高雄市,三民區,鼎金六巷,6號
807078,高雄市,三民區,鼎金六巷,8之   1號至之   2號
407002,臺中市,西屯區,西屯路三段宏福一巷,2之   5號至之   6號
407001,臺中市,西屯區,西屯路三段,150之  31號至之  40號''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        assert dir_.find('高雄市三民區鼎金六巷6號') == '807076'
        assert dir_.find('高雄市三民區鼎金六巷8之1號') == '807078'
        assert dir_.find('高雄市三民區鼎金6巷8之2號') == '807078'
        assert dir_.find('高雄市三民區鼎金一巷15之3號') == '807077'
        assert dir_.find('臺中市西屯區西屯路三段宏福一巷2之5號') == '407002'
        # no rule matches, but the lane is known
        assert dir_.find('高雄市三民區鼎金六巷99號') == '80707'
        assert dir_.find('高雄市三民區鼎金二巷1號') == '80707'
        assert dir_.find('臺中市西屯區西屯路三段150之31號') == '407001'
    finally:
        dir_.close()

def test_find_numbered_lane_of_longer_head():

    # 276巷 is only a part of another head address here; it must not hide
    # the rules of the road.

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
320042,桃園市,中壢區,中山東路一段,276巷全
320041,桃園市,中壢區,中山東路一段,雙 300號以上
320043,桃園市,中壢區,中山東路一段２７６巷中興二村,全''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        assert dir_.find('桃園市中壢區中山東路一段276巷1號') == '320042'
        assert dir_.find('桃園市中壢區中山東路一段276巷中興二村1號') == '320043'
        assert dir_.find('桃園市中壢區中山東路一段300號') == '320041'
    finally:
        dir_.close()

def test_find_and_above_subno():

    # 27之13號及以上附號 means 27之13號, 27之14號, ..., but not 29號.

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
833513,高雄市,鳥松區,大埤路,27之  13號及以上附號
833511,高雄市,鳥松區,大埤路,29之  11號至之 272號
833512,高雄市,鳥松區,大埤路,29之 273號及以上附號
833402,高雄市,鳥松區,大埤路,123之   6號''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        assert dir_.find('高雄市鳥松區大埤路27之13號') == '833513'
        assert dir_.find('高雄市鳥松區大埤路27之99號') == '833513'
        assert dir_.find('高雄市鳥松區大埤路29之11號') == '833511'
        assert dir_.find('高雄市鳥松區大埤路29之272號') == '833511'
        assert dir_.find('高雄市鳥松區大埤路29之273號') == '833512'
        assert dir_.find('高雄市鳥松區大埤路29之999號') == '833512'
        assert dir_.find('高雄市鳥松區大埤路123之6號') == '833402'
        # no rule claims them
        assert dir_.find('高雄市鳥松區大埤路27之12號') == '833'
        assert dir_.find('高雄市鳥松區大埤路28號') == '833'
    finally:
        dir_.close()

def test_find_overlapped_rules():

    # The rules may overlap; the one comes first in the CSV wins, but the rule
    # for the whole road (全) is the last resort. These were confirmed with the
    # query system of Chunghwa Post.

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
403252,臺中市,西區,五權路,2之 106號至之 107號
403010,臺中市,西區,五權路,2之  31號至之 174號
106620,臺北市,大安區,和平東路二段,雙  38號至  42之   1號
106026,臺北市,大安區,和平東路二段,雙  42號以下
241619,新北市,三重區,六張街,單  85號至 101號
241045,新北市,三重區,六張街,單  83號以下
241032,新北市,三重區,六張街,單  87號至 125號
220313,新北市,板橋區,民生路三段,單 315號至 323號
220010,新北市,板橋區,民生路三段,單全
220008,新北市,板橋區,民生路三段,單 313號以下
220008,新北市,板橋區,民生路三段,單 325號以上''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        assert dir_.find('臺中市西區五權路2之106號') == '403252'
        assert dir_.find('臺中市西區五權路2之105號') == '403010'
        assert dir_.find('臺北市大安區和平東路二段42號') == '106620'
        assert dir_.find('臺北市大安區和平東路二段36號') == '106026'
        assert dir_.find('新北市三重區六張街87號') == '241619'
        assert dir_.find('新北市三重區六張街103號') == '241032'
        assert dir_.find('新北市板橋區民生路三段1號') == '220008'
        assert dir_.find('新北市板橋區民生路三段313號') == '220008'
        assert dir_.find('新北市板橋區民生路三段315號') == '220313'
        assert dir_.find('新北市板橋區民生路三段313之1號') == '220010'
    finally:
        dir_.close()

def test_address_normalize_positional_numerals():

    # 二一 is 21, not 十一

    assert Address.normalize('文二一街') == '文21街'
    assert Address.normalize('文三一街') == '文31街'
    assert Address.normalize('文七三街') == '文73街'
    assert Address.normalize('大源十一街') == '大源11街'
    assert Address.normalize('大源二一街') == '大源21街'
    assert Address.normalize('大源二十一街') == '大源21街'

def test_find_positional_numerals():

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
333010,桃園市,龜山區,文二一街,全
333011,桃園市,龜山區,文三一街,全
333006,桃園市,龜山區,文七一街,全
411017,臺中市,太平區,大源十一街,全
411018,臺中市,太平區,大源三一街,全''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        assert dir_.find('桃園市龜山區文二一街1號') == '333010'
        assert dir_.find('桃園市龜山區文三一街1號') == '333011'
        assert dir_.find('桃園市龜山區文七一街1號') == '333006'
        assert dir_.find('桃園市龜山區文71街1號') == '333006'
        assert dir_.find('臺中市太平區大源十一街1號') == '411017'
        assert dir_.find('臺中市太平區大源三一街1號') == '411018'
    finally:
        dir_.close()

def test_find_neighborhood_before_village_road():

    # The 鄰 is never a part of the head address, but the 村 or 里 may be,
    # e.g., 通南里中山路.

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
357004,苗栗縣,通霄鎮,通南里中山路,全
357007,苗栗縣,通霄鎮,五南里中山路,全
357006,苗栗縣,通霄鎮,中正路,單 179號以下
357003,苗栗縣,通霄鎮,中正路,單 181號以上
435059,臺中市,梧棲區,梧棲路德鄰巷,全''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        assert dir_.find('苗栗縣通霄鎮通南里中山路100號') == '357004'
        assert dir_.find('苗栗縣通霄鎮通南里5鄰中山路100號') == '357004'
        assert dir_.find('苗栗縣通霄鎮通南里五鄰中山路100號') == '357004'
        assert dir_.find('苗栗縣通霄鎮通南里20鄰中山路21巷72號') == '357004'
        assert dir_.find('苗栗縣通霄鎮五南里3鄰中山路1號') == '357007'
        # the 里 isn't a part of the head address here
        assert dir_.find('苗栗縣通霄鎮通東里8鄰中正路181號') == '357003'
        assert dir_.find('苗栗縣通霄鎮8鄰中正路179號') == '357006'
        # it isn't a 鄰
        assert dir_.find('臺中市梧棲區梧棲路德鄰巷1號') == '435059'
    finally:
        dir_.close()

def test_find_village_before_numbered_lane_name():

    # 東一巷 is the name of a lane; the 里 and 鄰 before it are insignificant.

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
544002,南投縣,國姓鄉,東一巷,全
544102,南投縣,國姓鄉,東二巷,連  13號以下
544003,南投縣,國姓鄉,中正路一段,全''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        assert dir_.find('南投縣國姓鄉東一巷1號') == '544002'
        assert dir_.find('南投縣國姓鄉石門村東一巷1號') == '544002'
        assert dir_.find('南投縣國姓鄉石門村5鄰東一巷1號') == '544002'
        assert dir_.find('南投縣國姓鄉石門村5鄰東二巷13號') == '544102'
        assert dir_.find('南投縣國姓鄉石門村5鄰中正路一段7號') == '544003'
    finally:
        dir_.close()

from zipcodetw.util import load_variants_csv, _variants_csv_path

def test_load_variants_csv():

    variant_standard_map = load_variants_csv(io.StringIO('''variant,standard,note
台,臺,台北市
脚,腳

槺榔,康榔,後龍鎮槺榔二街
'''))
    assert variant_standard_map == {'': {'台': '臺', '脚': '腳', '槺榔': '康榔'}}

    assert load_variants_csv(io.StringIO('variant,standard,note\n')) == {'': {}}

    # a variant may have another standard in an area
    assert load_variants_csv(io.StringIO('''variant,standard,note,area
畓,隙,山畓路,岡山區
畓,沓
''')) == {'': {'畓': '沓'}, '岡山區': {'畓': '隙'}}

    for bad_csv in [
        # no header
        '',
        '台,臺,台北市\n',
        # reserved by the normalization
        'variant,standard,note\n-,至\n',
        'variant,standard,note\n一,壹\n',
        'variant,standard,note\n１,壹\n',
        'variant,standard,note\n二街,貳街\n',
        'variant,standard,note\n台\n',
        'variant,standard,note\n台,\n',
        'variant,standard,note\n,臺\n',
        'variant,standard,note\n臺,臺\n',
        'variant,standard,note\n台,臺,台北市,extra\n',
        # duplicate
        'variant,standard,note\n台,臺\n台,颱\n',
        'variant,standard,note,area\n畓,沓\n畓,隙,,岡山區\n畓,田,,岡山區\n',
        # not an area
        'variant,standard,note,area\n畓,沓\n畓,隙,,岡山\n',
        # an area only overrides a variant of everywhere
        'variant,standard,note,area\n畓,隙,,岡山區\n',
        # the standard of an area is a variant, too
        'variant,standard,note,area\n台,臺\n畓,沓\n畓,台,,岡山區\n',
        # the standard is a variant, too
        'variant,standard,note\n台,臺\n臺,台\n',
        'variant,standard,note\n舘,館\n館前,舘前\n',
    ]:
        try:
            load_variants_csv(io.StringIO(bad_csv))
        except ValueError:
            pass
        else:
            assert False, bad_csv

def test_variants_csv():

    # the file shipped with the package

    with open(_variants_csv_path, encoding='utf-8', newline='') as f:
        variant_standard_map = load_variants_csv(f)

    assert variant_standard_map['']['台'] == '臺'
    for area, area_variant_standard_map in variant_standard_map.items():
        for variant, standard in area_variant_standard_map.items():
            assert Address.normalize(area+variant) == area+standard

def test_find_variants():

    # the variants found in the addresses of Miaoli

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
350006,苗栗縣,竹南鎮,鹽館前,全
351008,苗栗縣,頭份市,雞心壩,全
356010,苗栗縣,後龍鎮,公司寮,全
356007,苗栗縣,後龍鎮,松仔腳,全
358009,苗栗縣,苑裡鎮,上館,連 123號以下
358010,苗栗縣,苑裡鎮,上館,連 124號至 167號
360005,苗栗縣,苗栗市,文峰街,連  83號以下
360015,苗栗縣,苗栗市,文峰街,連  85號以上
367001,苗栗縣,三義鄉,雙連潭,全''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        assert dir_.find('苗栗縣竹南鎮開元里1鄰塩舘前1號') == '350006'
        assert dir_.find('苗栗縣頭份市新華里7鄰鷄心壩7號') == '351008'
        assert dir_.find('苗栗縣後龍鎮龍津里7鄰公司竂79號') == '356010'
        assert dir_.find('苗栗縣後龍鎮龍坑里10鄰松仔脚95之9號') == '356007'
        assert dir_.find('苗栗縣苑裡鎮上舘里7鄰上舘132號') == '358010'
        assert dir_.find('苗栗縣苗栗市北苗里40鄰文峯街62號六樓之2') == '360005'
        assert dir_.find('苗栗縣三義鄉双潭村6鄰双連潭86之6號') == '367001'
        # the standard forms still work
        assert dir_.find('苗栗縣後龍鎮松仔腳95之9號') == '356007'
    finally:
        dir_.close()

def test_find_variant_bu():

    # 廍 (a sugar mill) is written as 部 by the post office

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
959001,臺東縣,東河鄉,都蘭,全
959002,臺東縣,東河鄉,舊部,全''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        assert dir_.find('台東縣東河鄉都蘭村47鄰舊廍8號') == '959002'
        assert dir_.find('台東縣東河鄉都蘭村47鄰舊部8號') == '959002'
    finally:
        dir_.close()

def test_address_normalize_temporary_no():

    # 臨 marks a temporary house number and is not part of the road name

    assert Address.normalize('下埤臨1號') == '下埤1號'
    assert Address.normalize('下埤臨1之1號') == '下埤1之1號'
    assert Address.normalize('臨江街臨5號') == '臨江街5號'
    # but a lane named with 臨 keeps it
    assert Address.normalize('五甲二路臨一巷3號') == '五甲2路臨1巷3號'
    assert Address.normalize('臨海路3號') == '臨海路3號'

def test_address_normalize_subno_after_no():

    # 1號之1 is written 1之1號 by the post office

    assert Address.normalize('下埤1號之1') == '下埤1之1號'
    assert Address.normalize('下埤1號之1之2') == '下埤1之1之2號'
    assert Address.normalize('下埤1號-1') == '下埤1之1號'
    # but it is unclear whether 之2 is a sub-number or a floor
    assert Address.normalize('市府路1號之2樓') == '市府路1號之2樓'
    assert Address.normalize('市府路1號3樓之2') == '市府路1號3樓之2'

def test_address_tokenize_no_after_floor():

    # the number after a floor, e.g., 四樓之1, is dropped

    expected = Address.tokenize('中心路102之8號四樓')
    assert expected[-1] == ('4', '', '', '樓')
    for addr_str in ('中心路102之8號四樓之1', '中心路102之8號4樓-12', '中心路102之8號四樓之一', '中心路102之8號四樓之十二'):
        assert Address.tokenize(addr_str) == expected, addr_str
    # but not another floor
    assert Address.tokenize('市府路1號2樓之3樓')[-3:] == [('2', '', '', '樓'), ('', '', '之', ''), ('3', '', '', '樓')]
    assert Address.tokenize('市府路1號2樓之12樓')[-3:] == [('2', '', '', '樓'), ('', '', '之', ''), ('12', '', '', '樓')]
    # nor the number before the floor
    assert Address.tokenize('市府路1號之2樓') == [('', '', '市府', '路'), ('1', '', '', '號'), ('', '', '之', ''), ('2', '', '', '樓')]

def test_find_no_after_floor():

    # The number after a floor doesn't make find drop the 里 of a road whose
    # name has one (issue #2).

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
356003,苗栗縣,後龍鎮,埔頂里中心路,全
356004,苗栗縣,後龍鎮,大山里中心路,全
830695,高雄市,鳳山區,四維街,雙 116號至 152號 2樓以上
830061,高雄市,鳳山區,四維街,雙 116號至 152號 1樓''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        assert dir_.find('苗栗縣後龍鎮埔頂里9鄰中心路102之8號四樓') == '356003'
        assert dir_.find('苗栗縣後龍鎮埔頂里9鄰中心路102之8號四樓之1') == '356003'
        assert dir_.find('苗栗縣後龍鎮大山里中心路102號四樓之一') == '356004'
        # the floor still matters
        assert dir_.find('高雄市鳳山區四維街130號十樓之2') == '830695'
        assert dir_.find('高雄市鳳山區四維街130號一樓之2') == '830061'
    finally:
        dir_.close()

def test_find_temporary_no_and_subno_after_no():

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
600079,嘉義市,西區,下埤,全
100001,臺北市,中正區,測試路,單   1號至   5號
100002,臺北市,中正區,測試路,單   7之   1號
100003,臺北市,中正區,測試路,雙   2號以上''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        assert dir_.find('嘉義市西區下埤里11鄰下埤臨1號之1') == '600079'
        assert dir_.find('嘉義市西區下埤里11鄰下埤臨1號') == '600079'
        assert dir_.find('臺北市中正區測試路7之1號') == '100002'
        assert dir_.find('臺北市中正區測試路7號之1') == '100002'
        assert dir_.find('臺北市中正區測試路臨7號之1') == '100002'
        assert dir_.find('臺北市中正區測試路臨3號') == '100001'
        assert dir_.find('臺北市中正區測試路臨4號') == '100003'
    finally:
        dir_.close()

def test_find_subno_within_upper_bound():

    # The upper bound of a range covers its sub-numbers as an ordinary match,
    # so the order of the CSV decides between it and another range, and the
    # rule for the whole road (全) still goes last. The results are confirmed
    # against Chunghwa Post's query system.

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
241776,新北市,三重區,集仁街,雙 158號至 160號
241074,新北市,三重區,集仁街,全
106641,臺北市,大安區,光復南路,雙 630號至 660號
106048,臺北市,大安區,光復南路,雙 600號以上
807495,高雄市,三民區,陽明路,雙 298號至 302號
807035,高雄市,三民區,陽明路,雙 298號以上
104489,臺北市,中山區,長春路,雙 100號至 106號
104089,臺北市,中山區,長春路,雙 106號至 116號
105404,臺北市,松山區,八德路二段,雙 424號至 426號
105040,臺北市,松山區,八德路二段,雙 426號以上
110408,臺北市,信義區,基隆路一段,雙 176號至 178號
110612,臺北市,信義區,基隆路一段,雙 398號至 400號
110058,臺北市,信義區,基隆路一段,雙 126號至 176巷
110053,臺北市,信義區,基隆路一段,雙 380號至 398號
241606,新北市,三重區,大同北路,雙 128號至 132巷
241034,新北市,三重區,大同北路,雙 120號至 158號''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        # within the upper bound of a range, not a wider rule
        assert dir_.find('新北市三重區集仁街160號之1') == '241776'
        assert dir_.find('臺北市大安區光復南路660號之1') == '106641'
        assert dir_.find('高雄市三民區陽明路302號之1') == '807495'
        assert dir_.find('高雄市三民區陽明路302之1號') == '807495'
        # the upper bound of one range and the lower bound of another
        assert dir_.find('臺北市中山區長春路106號之1') == '104489'
        assert dir_.find('臺北市松山區八德路二段426號之1') == '105404'
        assert dir_.find('臺北市信義區基隆路一段398號之1') == '110612'
        assert dir_.find('臺北市信義區基隆路一段176號之1') == '110408'
        # an upper bound of a lane
        assert dir_.find('新北市三重區大同北路132號之1') == '241606'
        # the wider rules still cover the other numbers
        assert dir_.find('新北市三重區集仁街162號') == '241074'
        assert dir_.find('臺北市大安區光復南路662號') == '106048'
        assert dir_.find('高雄市三民區陽明路304號') == '807035'
    finally:
        dir_.close()

def test_find_variants_of_instead_32():

    # the replacement characters of Chunghwa Post (instead_32.xls)

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
100054,臺北市,中正區,廈門街,單  69號以下
227001,新北市,雙溪區,石筍,連   9號以下
314002,新竹縣,北埔鄉,水祭子,全
327006,桃園市,新屋區,番婆汶,全
553005,南投縣,水里鄉,回窯路,全
613014,嘉義縣,朴子市,小康榔,全
624001,嘉義縣,義竹鄉,三腳貓,全
721007,臺南市,麻豆區,尪祖廟,全
880033,澎湖縣,馬公市,時裡,全
100099,臺北市,中正區,其他路,全
227099,新北市,雙溪區,其他路,全
314099,新竹縣,北埔鄉,其他路,全
327099,桃園市,新屋區,其他路,全
553099,南投縣,水里鄉,其他路,全
613099,嘉義縣,朴子市,其他路,全
624099,嘉義縣,義竹鄉,其他路,全
721099,臺南市,麻豆區,其他路,全
880099,澎湖縣,馬公市,其他路,全''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        # 厦 and 笋 is 筍 to the post office, not 夏 and 尹 in the file
        assert dir_.find('臺北市中正區厦門街1號') == '100054'
        assert dir_.find('新北市雙溪區石笋1號') == '227001'
        assert dir_.find('新竹縣北埔鄉水磜子1號') == '314002'
        assert dir_.find('桃園市新屋區番婆坟1號') == '327006'
        assert dir_.find('南投縣水里鄉硘磘路1號') == '553005'
        assert dir_.find('嘉義縣朴子市小槺榔1號') == '613014'
        assert dir_.find('嘉義縣義竹鄉三脚猫1號') == '624001'
        assert dir_.find('臺南市麻豆區尫祖庙1號') == '721007'
        assert dir_.find('澎湖縣馬公市嵵裡1號') == '880033'
    finally:
        dir_.close()

def test_find_variants_of_kaohsiung():

    # 磘 is written as 嗂 or 窯 in the file, 碱 as 鹼, 寳 as 寶, 畓 as 沓,
    # 衆 as 眾, 廸 as 迪, 褔 as 福, 鍚 as 錫, 横 as 橫 and 堺 as 界

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
832013,高雄市,林園區,頂嗂溝,全
832099,高雄市,林園區,其他路,全
557007,南投縣,竹山鎮,回嗂新村,全
557099,南投縣,竹山鎮,其他路,全
830045,高雄市,鳳山區,武營路台鹼新村,全
830099,高雄市,鳳山區,其他路,全
845053,高雄市,內門區,寶林,全
845099,高雄市,內門區,其他路,全
812017,高雄市,小港區,山沓路,全
812099,高雄市,小港區,其他路,全
820113,高雄市,岡山區,眾和巷,28弄全
820099,高雄市,岡山區,其他路,全
804013,高雄市,鼓山區,迪化街,全
804099,高雄市,鼓山區,其他路,全
803004,高雄市,鹽埕區,五福四路,全
803099,高雄市,鹽埕區,其他路,全
849001,高雄市,那瑪夏區,錫安山,全
849099,高雄市,那瑪夏區,其他路,全
807004,高雄市,三民區,中華橫巷,單  23號以上
807006,高雄市,三民區,中華橫巷,單  21號以下
825007,高雄市,橋頭區,北界西路,全
825099,高雄市,橋頭區,其他路,全''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        assert dir_.find('高雄市林園區廣應里30鄰頂磘溝119巷57弄12之2號') == '832013'
        assert dir_.find('高雄市林園區頂嗂溝119巷57弄12之2號') == '832013'
        assert dir_.find('高雄市林園區頂窯溝119巷57弄12之2號') == '832013'
        assert dir_.find('南投縣竹山鎮硘磘新村1號') == '557007'
        assert dir_.find('830高雄市鳳山區武漢里6鄰武營路台碱新村3巷4之3號') == '830045'
        assert dir_.find('高雄市鳳山區武營路台鹼新村3巷4之3號') == '830045'
        assert dir_.find('8450高雄市內門區永富里8鄰寳林1之11號') == '845053'
        assert dir_.find('高雄市內門區永富里8鄰寶林1之11號') == '845053'
        # confirmed against Chunghwa Post's API, which doesn't know 廸, 鍚
        # or 横 but knows 迪化街, 錫安山 and 中華橫巷
        assert dir_.find('高雄市小港區山明里11鄰山畓路28號') == '812017'
        assert dir_.find('高雄市岡山區嘉峰里7鄰衆和巷28弄45號') == '820113'
        assert dir_.find('高雄市鼓山區平和里16鄰廸化街16號四樓') == '804013'
        assert dir_.find('高雄市鹽埕區育仁里9鄰五褔四路82號') == '803004'
        assert dir_.find('高雄市那瑪夏區南沙魯里6鄰鍚安山36號') == '849001'
        assert dir_.find('高雄市三民區德西里3鄰中華横巷35號') == '807004'
        assert dir_.find('高雄市橋頭區頂鹽里1鄰北堺西路10號') == '825007'
    finally:
        dir_.close()

def test_find_variants_of_miaoli():

    # 㕑 is written as 廚 in the file, 敍 as 敘, 啓 as 啟, 薫 as 薰 and 内 as 內

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
368002,苗栗縣,西湖鄉,楓廚,全
368099,苗栗縣,西湖鄉,其他路,全
354002,苗栗縣,獅潭鄉,敘暢,全
354099,苗栗縣,獅潭鄉,其他路,全
357001,苗栗縣,通霄鎮,啟新路,全
357099,苗栗縣,通霄鎮,其他路,全
350002,苗栗縣,竹南鎮,迎薰路,全
350003,苗栗縣,竹南鎮,塭內,全''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        assert dir_.find('苗栗縣西湖鄉湖東村3鄰楓㕑25之1號') == '368002'
        assert dir_.find('苗栗縣獅潭鄉永興村7鄰敍暢57號') == '354002'
        assert dir_.find('苗栗縣通霄鎮白東里17鄰啓新路60號') == '357001'
        assert dir_.find('苗栗縣竹南鎮中港里14鄰迎薫路83號') == '350002'
        assert dir_.find('苗栗縣竹南鎮港墘里12鄰塭内35之1號') == '350003'
        assert Address.normalize('陜西路103號') == '陝西路103號'
    finally:
        dir_.close()

def test_find_variants_of_area():

    # 畓 is 隙 in 岡山區 but 沓 in 小港區, and 畑 is 田 in 山霸畑路 but 煙
    # elsewhere; confirmed against Chunghwa Post's API (issue #6)

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
812017,高雄市,小港區,山沓路,全
812099,高雄市,小港區,其他路,全
820104,高雄市,岡山區,山隙路,全
820099,高雄市,岡山區,其他路,全
827011,高雄市,彌陀區,山霸田路,全
827099,高雄市,彌陀區,其他路,全''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        assert dir_.find('820高雄市岡山區三和里5鄰山畓路105巷20號') == '820104'
        assert dir_.find('高雄市 岡山 區 山畓路 49之1號') == '820104'
        assert dir_.find('高雄市岡山區山隙路49之1號') == '820104'
        assert dir_.find('高雄市小港區山明里11鄰山畓路28號') == '812017'
        assert dir_.find('8270高雄市彌陀區鹽埕里24鄰山霸畑路77巷81之7號') == '827011'
        assert Address.normalize('平畑') == '平煙'
    finally:
        dir_.close()

def test_address_normalize_malformed_no():

    # 0 written as a letter
    assert Address.normalize('熱河一街45Ｏ巷18號') == '熱河1街450巷18號'
    assert Address.normalize('同盟三路1OO號') == '同盟3路100號'
    # 第 before a number, and 之 without a number
    assert Address.normalize('外安第34號') == '外安34號'
    assert Address.normalize('外安第34之1號2樓') == '外安34之1號2樓'
    assert Address.normalize('前鎮第一公有臨時市場') == '前鎮第一公有臨時市場'
    assert Address.normalize('第三十一號碼頭1號') == '第31號碼頭1號'
    assert Address.normalize('中正路二段401之號') == '中正路2段401號'
    # the old address repeated in the new one
    assert Address.normalize(
        '高雄市甲仙區小林里8鄰高雄縣甲仙鄉小林村8鄰五里路52之1號'
    ) == '高雄市甲仙區小林里8鄰8鄰五里路52之1號'
    assert Address.normalize('臺東縣太麻里鄉') == '臺東縣太麻里鄉'

def test_find_misspelled_road_of_kaohsiung():

    # the remaining addresses of issue #6, confirmed against Chunghwa Post's
    # API with the name in the CSV

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
830026,高雄市,鳳山區,鎮東路,2巷全
830023,高雄市,鳳山區,鎮東街,全
806034,高雄市,前鎮區,興仁路,全
806008,高雄市,前鎮區,粵江街,全
806035,高雄市,前鎮區,復興三巷,17之   1號至之   8號
806038,高雄市,前鎮區,復興三巷,17之   9號至之  53號
806036,高雄市,前鎮區,復興路,全
807017,高雄市,三民區,十全路,全
807014,高雄市,三民區,綏遠二街,全
807020,高雄市,三民區,熱河一街,單 313號以下
807021,高雄市,三民區,熱河一街,雙 322號以上
807320,高雄市,三民區,同盟三路,雙 270號至 278號
807005,高雄市,三民區,同盟三路,雙 280號至 442號
833171,高雄市,鳥松區,松埔路南巷,全
833501,高雄市,鳥松區,球場路,單 185號至 199號
833161,高雄市,鳥松區,球場路,全
802401,高雄市,苓雅區,福德二路,77號 3樓
802012,高雄市,苓雅區,福德二路,全
802046,高雄市,苓雅區,苓中路,全
801009,高雄市,前金區,永恆街,全
801099,高雄市,前金區,其他路,全
803004,高雄市,鹽埕區,堀江街,全
803099,高雄市,鹽埕區,其他路,全
827010,高雄市,彌陀區,鹽埕大路北一巷,全
827099,高雄市,彌陀區,其他路,全
849001,高雄市,那瑪夏區,錫安山,全
849099,高雄市,那瑪夏區,其他路,全
823004,高雄市,田寮區,外安,全
823099,高雄市,田寮區,其他路,全
843005,高雄市,美濃區,中正路二段,單 335號至 869號
843009,高雄市,美濃區,中正路二段,單 333號以下
847002,高雄市,甲仙區,五里路,全
847099,高雄市,甲仙區,其他路,全''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        for addr_str, zipcode in [
            # the 路 before a lane is omitted
            ('高雄市鳳山區瑞竹里24鄰鎮東二巷71之33號', '830026'),
            ('高雄市前鎮區興仁里5鄰興仁一巷172號', '806034'),
            ('高雄市三民區安生里14鄰十全三巷25號', '807017'),
            ('高雄市鳥松區坔埔里17鄰松埔南巷1之19號', '833171'),
            # a named lane is within the 全 of the road
            ('高雄市鳥松區大華里16鄰球場路文中巷5號', '833161'),
            # 路 and 街 of a numbered road are confused
            ('高雄市三民區安宜里15鄰綏遠二路210號', '807014'),
            ('高雄市三民區達明里3鄰熱河一路450巷34號', '807021'),
            ('高雄市苓雅區五福里10鄰褔德二街246巷1之1號', '802012'),
            # the variant characters
            ('高雄市前金區東金里12鄰永恒街19號', '801009'),
            ('高雄市前鎮區竹西里14鄰粤江街23號四樓', '806008'),
            ('高雄市鹽埕區江南里13鄰崛江街23之2號', '803004'),
            ('高雄市彌陀區鹽埕里22鄰盬埕大路北一巷1之1號', '827010'),
            ('高雄市那瑪夏區南沙魯里6鄰錫鞍山23號', '849001'),
            # malformed
            ('高雄市三民區達明里3鄰熱河一街45Ｏ巷18號四樓之2', '807021'),
            ('高雄市三民區川東里10鄰同盟三路27Ｏ號七樓之1', '807320'),
            ('高雄市田寮區南安里2鄰外安第34號', '823004'),
            ('高雄市美濃區德興里11鄰中正路二段401之號', '843005'),
            ('高雄市甲仙區小林里8鄰高雄縣甲仙鄉小林村8鄰五里路52之1號', '847002'),
            # 復興三巷 has its own rules, so it isn't 復興路3巷
            ('高雄市前鎮區復興三巷17號', '80603'),
            # the road isn't a numbered one, and the post office gives 802 only
            ('高雄市苓雅區苓東里10鄰苓中街60號', '802'),
        ]:
            assert dir_.find(addr_str) == zipcode, addr_str
    finally:
        dir_.close()

def test_supplement_csv():

    # The supplement has the rules which the CSV of Chunghwa Post lacks but its
    # API knows (issue #6). The unresolved list has the answers of the API.

    import csv
    from zipcodetw import _chp_csv_path, _supplement_csv_path

    with open(_chp_csv_path, encoding='utf-8', newline='') as f:
        header, *rows = csv.reader(f)
    with open(_supplement_csv_path, encoding='utf-8', newline='') as f:
        supplement_header, *supplement_rows = csv.reader(f)

    assert supplement_header == header
    assert supplement_rows

    def to_lines(rows):
        f = io.StringIO()
        csv.writer(f).writerows([header, *rows])
        return io.StringIO(f.getvalue())

    cities = {row[1] for row in supplement_rows}
    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(to_lines(row for row in rows if row[1] in cities))

    # the ones out of Kaohsiung (issue #5, and OSM's of Hsinchu County)
    others = [
        ('新竹縣新埔鎮旱坑里1鄰上樟樹林3號', '305', '305048'),
        ('新竹縣新埔鎮旱坑里3鄰上樟樹林15號', '305', '305048'),
        ('新竹縣新埔鎮旱坑里2鄰上樟樹林17號', '305', '305048'),
        ('新竹縣新埔鎮旱坑里6鄰下樟樹林4之1號', '305', '305048'),
        ('新竹縣芎林鄉上山村2鄰文山路542號', '307', '307003'),
        ('新竹縣芎林鄉文山路540號', '307', '307'),
        ('臺中市西區忠誠里2鄰臺灣大道二段575號', '403', '403020'),
        ('臺中市西區臺灣大道二段579號', '403', '403'),
        ('南投縣集集鎮集集里10鄰初中四街22號', '552', '552004'),
        ('南投縣集集鎮初中四街35號', '552', '552004'),
    ]

    list_path = Path(__file__).parent/'verified_data'/'Kaohsiung_unresolved.txt'
    if not list_path.exists():
        pytest.skip('needs the unresolved list')
    answers = [
        line.split('\t') for line in list_path.read_text(encoding='utf-8').splitlines()
        if '\t' in line and not line.startswith('#')
    ]+others

    try:
        # drop a rule of the supplement once the CSV covers it
        for addr_str, _, _ in answers:
            assert len(dir_.find(addr_str)) < 6, addr_str

        dir_.load_chp_csv(to_lines(supplement_rows))

        for addr_str, _, post_zipcode in answers:
            zipcode = dir_.find(addr_str)
            if len(post_zipcode) == 6:
                assert zipcode == post_zipcode, addr_str
            else:
                assert len(zipcode) < 6, addr_str

        # the rules only cover the floors which the API knows
        assert dir_.find('高雄市鳳山區四維街146號3樓') == '830695'
        assert len(dir_.find('高雄市楠梓區創新路886號6樓')) < 6
        # the rules of the CSV are unchanged
        assert dir_.find('高雄市鳳山區中山東路90巷16號') == '830661'
    finally:
        dir_.close()

def test_load_duplicated_rules():

    # The post office gives several ZIP codes to a same rule. Its API gives the
    # smallest one of a single number.

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
730212,臺南市,新營區,大同路,55號
730211,臺南市,新營區,大同路,55號
730008,臺南市,新營區,大同路,全
407664,臺中市,西屯區,文心路二段,99號 1樓
407663,臺中市,西屯區,文心路二段,99號 1樓
407059,臺中市,西屯區,文心路二段,全
830030,高雄市,鳳山區,華山街,單 189巷以上
830029,高雄市,鳳山區,華山街,單 189巷以上''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        assert dir_.find('臺南市新營區大同路55號') == '730211'
        assert dir_.find('臺南市新營區大同路56號') == '730008'
        assert dir_.find('臺中市西屯區文心路二段99號') == '407663'
        # the first one of a range is kept
        assert dir_.find('高雄市鳳山區華山街191號') == '830030'
    finally:
        dir_.close()

def test_load_override_csv():

    header = 'ZIPCODE,CITY,AREA,ROAD,SCOOP\n'
    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(io.StringIO(header+'''830351,高雄市,鳳山區,華山街,單 195號至 211號
830029,高雄市,鳳山區,華山街,單 189巷以上
830030,高雄市,鳳山區,華山街,單 189巷以上'''))

    try:
        assert dir_.find('高雄市鳳山區華山街191號') == '830029'
        dir_.load_override_csv(io.StringIO(header+'830030,高雄市,鳳山區,華山街,單 189巷以上'))
        assert dir_.find('高雄市鳳山區華山街191號') == '830030'
        # the order of the rules is unchanged
        assert dir_.find('高雄市鳳山區華山街195號') == '830351'
        # an override of no rule is stale
        with pytest.raises(ValueError):
            dir_.load_override_csv(io.StringIO(header+'830030,高雄市,鳳山區,華山街,單 190巷以上'))
    finally:
        dir_.close()

def test_overrides_csv():

    # Every rule of a range or a whole road which the CSV of Chunghwa Post gives
    # several ZIP codes must be in the overrides, by the answers of its API.

    import csv
    from zipcodetw import _chp_csv_path, _overrides_csv_path

    with open(_chp_csv_path, encoding='utf-8', newline='') as f:
        header, *rows = csv.reader(f)
    with open(_overrides_csv_path, encoding='utf-8', newline='') as f:
        overrides_header, *override_rows = csv.reader(f)

    assert overrides_header == header

    rule_zipcodes_map = {}
    for zipcode, *rule in rows:
        rule_zipcodes_map.setdefault(tuple(rule), set()).add(zipcode)
    duplicated = {
        rule: zipcodes for rule, zipcodes in rule_zipcodes_map.items()
        if len(zipcodes) > 1
    }

    overrides = {tuple(rule): zipcode for zipcode, *rule in override_rows}
    assert len(overrides) == len(override_rows)
    assert set(overrides) == {
        rule for rule in duplicated
        if not Rule(''.join(rule), ''.join(rule[:-1])).is_single_no()
    }
    for rule, zipcode in overrides.items():
        assert zipcode in duplicated[rule], rule

    def to_lines(rows):
        f = io.StringIO()
        csv.writer(f).writerows([header, *rows])
        return io.StringIO(f.getvalue())

    heads = {rule[:-1] for rule in duplicated}
    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(to_lines(row for row in rows if tuple(row[1:-1]) in heads))
    dir_.load_override_csv(to_lines(override_rows))

    try:
        for addr_str, zipcode in [
            # the API gives the smallest one of a single number
            ('臺北市大安區羅斯福路四段1號', '106216'),
            ('新北市淡水區英專路151號', '251301'),
            ('臺中市西屯區臺灣大道四段1650號', '407219'),
            ('彰化縣員林市惠明街319號', '510203'),
            ('南投縣魚池鄉秀水路233號', '555201'),
            ('雲林縣虎尾鎮明正路38號', '632201'),
            ('臺南市新營區大同路55號', '730211'),
            ('臺南市新營區民治路36號', '730201'),
            # the overrides
            ('新北市板橋區民生路一段6號', '220078'),
            ('新北市板橋區民生路一段26號', '220078'),
            ('高雄市鳳山區明昌街1號', '830023'),
            ('高雄市鳳山區華山街191號', '830030'),
            ('高雄市鳳山區華山街195號', '830351'),
            ('高雄市鳳山區華山街234巷1號', '830030'),
            ('高雄市鳳山區華山街260號', '830352'),
            ('高雄市鳳山區華山街300號', '830030'),
        ]:
            assert dir_.find(addr_str) == zipcode, addr_str
    finally:
        dir_.close()

def test_find_variant_ke():

    # 壳 is written as 殼 by the post office

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
439013,臺中市,大安區,龜殼路,單 137號以下
439027,臺中市,大安區,龜殼路,單 155號以上
439013,臺中市,大安區,龜殼路,雙 182號以下
439027,臺中市,大安區,龜殼路,雙 200號以上''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        assert dir_.find('臺中市大安區龜壳里2鄰龜壳路110號') == '439013'
        assert dir_.find('臺中市大安區龜壳里11鄰龜壳路201號') == '439027'
        assert dir_.find('臺中市大安區龜殼路110號') == '439013'
    finally:
        dir_.close()

def test_address_normalize_basement_floor():

    # a basement floor is a negative floor, so it is within 地下3樓至2樓
    assert Address.tokenize('271號地下3樓') == [('271', '', '', '號'), ('-3', '', '', '樓')]
    assert Address.tokenize('271號地下三樓') == [('271', '', '', '號'), ('-3', '', '', '樓')]
    assert Address('復興路1段271號地下3樓').parse(-1) == (-3, 0)
    # a rule is normalized twice
    rule = Rule('271號地下 3樓至 2樓')
    assert rule.tokens == [('271', '', '', '號')]
    assert rule.floor_range == (-3, 2)
    # 地下層 has no number
    assert Address.tokenize('花源一街地下層') == [('', '', '花源1', '街'), ('', '', '地下層', '')]

def test_rule_init_floor_range():

    # the floor condition at the end of a rule is kept apart from its numbers
    rule = Rule('雙 188號至 202號 2樓以上')
    assert rule.tokens == [('188', '', '', '號'), ('202', '', '', '號')]
    assert rule.rule_tokens == {'雙', '至'}
    assert rule.floor_range == (2, None)
    assert Rule('雙 248號至 280號 2樓以下').floor_range == (None, 2)
    assert Rule('雙  20號以下 1樓').floor_range == (1, 1)
    assert Rule('雙  20號以下 1樓').rule_tokens == {'雙', '以下'}
    assert Rule('單 101號至 139號 3樓至12樓').floor_range == (3, 12)
    assert Rule('5號地下1樓').floor_range == (-1, -1)
    assert Rule('22巷雙  36號以下 3樓以上').tokens == [('22', '', '', '巷'), ('36', '', '', '號')]
    assert Rule('267巷全 1樓').rule_tokens == {'全'}
    assert Rule('153之   1號至之   2號 3樓以上').tokens == [('153', '之1', '', '號'), ('153', '之2', '', '號')]
    # a rule without a floor condition
    assert Rule('雙 288號至 306號').floor_range is None
    assert Rule('高雄市楠梓區惠豐街雙 286號至 300號', '高雄市楠梓區惠豐街').floor_range is None

def test_find_area_name_with_unit_char():

    # confirmed against Chunghwa Post's API

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
806030,高雄市,前鎮區,鎮川三巷,全
806033,高雄市,前鎮區,鎮東一街,全
806033,高雄市,前鎮區,鎮東街,全
806099,高雄市,前鎮區,其他路,全
412002,臺中市,大里區,中興路二段,全
412099,臺中市,大里區,其他路,全''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        assert dir_.find('高雄市前鎮區鎮東里6鄰鎮川三巷4號') == '806030'
        assert dir_.find('高雄市前鎮區鎮東里鎮東一街10號') == '806033'
        assert dir_.find('高雄市前鎮區鎮川三巷4號') == '806030'
        assert dir_.find('前鎮區鎮東街1號') == '806033'
        assert dir_.find('臺中市大里區中興路二段1號') == '412002'
    finally:
        dir_.close()

def test_find_place_with_road_of_its_name():

    # An old address may have a number right after a place, e.g., 玉庫106號,
    # which isn't in the directory. It is within the road of the same name,
    # 玉庫路, only if the rules of the road which cover more than one number
    # agree; the rules of a single number, e.g., 475號, are buildings.
    # Confirmed against Chunghwa Post's API, which maps 玉庫106號 to
    # 玉崑六街118號 and 玉庫33之3號 to 玉庫路612號, both 822001.

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
822001,高雄市,阿蓮區,玉安街,全
822410,高雄市,阿蓮區,玉庫路,475號
822409,高雄市,阿蓮區,玉庫路,555號
822001,高雄市,阿蓮區,玉庫路,全
822001,高雄市,阿蓮區,玉崑一街,全
822099,高雄市,阿蓮區,其他路,全
806030,高雄市,前鎮區,草衙一路,單 101號以下
806040,高雄市,前鎮區,草衙一路,單 103號以上
806099,高雄市,前鎮區,其他路,全
360013,苗栗縣,苗栗市,福星,連   7號至 239號
360031,苗栗縣,苗栗市,福星,連 240號以上
360004,苗栗縣,苗栗市,福星街,全''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        assert dir_.find('高雄市阿蓮區玉庫里9鄰玉庫106號') == '822001'
        assert dir_.find('822高雄市阿蓮區玉庫里3鄰玉庫33之3號') == '822001'
        assert dir_.find('高雄市阿蓮區玉庫106號') == '822001'
        # the road itself is unchanged
        assert dir_.find('高雄市阿蓮區玉庫路475號') == '822410'
        # the rules of the road don't agree
        assert dir_.find('高雄市前鎮區草衙1號') == '8060'
        # 福星 has its own rules, so 福星1號 isn't within 福星街 (360004); it
        # is the common part of the rules of 福星, and the post office gives
        # 360 only
        assert dir_.find('苗栗縣苗栗市福星1號') == '3600'
    finally:
        dir_.close()

def test_find_floor_range():

    # A rule may have a floor condition after its numbers. An address without
    # a floor is on the 1st floor. Confirmed against Chunghwa Post's API.

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
813753,高雄市,左營區,文萊路,雙 276號至 282號 2樓以上
813742,高雄市,左營區,文萊路,雙 288號至 306號
813002,高雄市,左營區,文萊路,雙 276號至 286號 1樓
811220,高雄市,楠梓區,惠豐街,雙 188號至 202號 2樓以上
811220,高雄市,楠梓區,惠豐街,雙 248號至 280號 3樓以上
811218,高雄市,楠梓區,惠豐街,雙 286號至 300號
811017,高雄市,楠梓區,惠豐街,雙 188號至 202號 1樓
811017,高雄市,楠梓區,惠豐街,雙 230號至 232號
811017,高雄市,楠梓區,惠豐街,雙 248號至 280號 2樓以下
811716,高雄市,楠梓區,加宏路,22巷單  21號以下
811716,高雄市,楠梓區,加宏路,22巷雙  36號以下 3樓以上
811012,高雄市,楠梓區,加宏路,22巷雙  36號以下 2樓以下
830695,高雄市,鳳山區,四維街,雙 116號至 152號 2樓以上
830061,高雄市,鳳山區,四維街,雙 106號至 112號
802426,高雄市,苓雅區,六合路,雙  56號至  60號 2樓以上
802015,高雄市,苓雅區,六合路,雙  56號至  60號地下 1樓至 1樓''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        assert dir_.find('高雄市左營區文萊路278號') == '813002'
        assert dir_.find('高雄市左營區文萊路278號1樓') == '813002'
        assert dir_.find('高雄市左營區文萊路278號3樓') == '813753'
        assert dir_.find('高雄市左營區新光里19鄰文萊路278號三樓') == '813753'
        assert dir_.find('高雄市楠梓區惠豐街202號') == '811017'
        assert dir_.find('高雄市楠梓區惠豐街202號1樓') == '811017'
        assert dir_.find('高雄市楠梓區惠豐街202號4樓') == '811220'
        assert dir_.find('高雄市楠梓區惠豐里16鄰惠豐街202號四樓') == '811220'
        assert dir_.find('高雄市楠梓區惠豐街250號') == '811017'
        assert dir_.find('高雄市楠梓區惠豐街250號2樓') == '811017'
        assert dir_.find('高雄市楠梓區惠豐街250號3樓') == '811220'
        assert dir_.find('高雄市楠梓區加宏路22巷36號') == '811012'
        assert dir_.find('高雄市楠梓區加宏路22巷36號2樓') == '811012'
        assert dir_.find('高雄市楠梓區加宏路22巷36號3樓') == '811716'
        # no rule covers the 1st floor
        assert dir_.find('高雄市鳳山區四維街130號') == '830'
        assert dir_.find('高雄市鳳山區四維街130號10樓') == '830695'
        assert dir_.find('高雄市鳳山區東門里13鄰四維街130號十樓') == '830695'
        # the basement
        assert dir_.find('高雄市苓雅區六合路56號地下1樓') == '802015'
        assert dir_.find('高雄市苓雅區六合路56號') == '802015'
        assert dir_.find('高雄市苓雅區六合路56號2樓') == '802426'
    finally:
        dir_.close()

def test_find_issue_5():

    # the addresses of issue #5, confirmed against Chunghwa Post's query system

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
402717,臺中市,南區,國光路,297號
402010,臺中市,南區,國光路,連 155號以下
402010,臺中市,南區,國光路,連 157號以上
402007,臺中市,南區,國光路,156號
100228,臺北市,中正區,青島東路,10號
100008,臺北市,中正區,青島東路,雙  10號以下
404015,臺中市,北區,邱厝北巷,全
404016,臺中市,北區,邱厝南巷,全
805003,高雄市,旗津區,復興三巷,17之   1號至之   8號
805002,高雄市,旗津區,復興三巷,17之   9號至之  53號
805002,高雄市,旗津區,復興巷,全
432311,臺中市,大肚區,仁德路,60號
432011,臺中市,大肚區,仁德路,單   3號至 181巷
432011,臺中市,大肚區,仁德路,雙  90號以下
402015,臺中市,南區,南平路,雙 238號至 294號
402016,臺中市,南區,南平路,296號
402015,臺中市,南區,南平路,雙 298號至 368號
402021,臺中市,南區,復興路一段,連 270號以下
402021,臺中市,南區,復興路一段,271號地下 3樓至 2樓
402026,臺中市,南區,復興路一段,271號 3樓以上
402021,臺中市,南區,復興路一段,連 272號以上''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        # a sub-number of a number which has its own rule only
        assert dir_.find('臺中市南區德義里25鄰國光路156之7號') == '402007'
        assert dir_.find('臺中市南區福興里15鄰南平路296之1號') == '402016'
        # the number itself and the other rules are unchanged
        assert dir_.find('臺中市南區國光路156號') == '402007'
        assert dir_.find('臺中市南區國光路157之1號') == '402010'
        # 297之1號 is within 157號以上, so the rule of 297號 isn't the one
        assert dir_.find('臺中市南區國光路297之1號') == '402010'
        # the upper bound of 以下 goes before the number, confirmed against
        # Chunghwa Post's query system
        assert dir_.find('臺北市中正區青島東路10之1號') == '100008'
        assert dir_.find('臺北市中正區青島東路10號') == '100228'

        # 邱厝北一巷 isn't in the directory; it is within 邱厝北巷
        assert dir_.find('臺中市北區崇德里1鄰邱厝北一巷27號') == '404015'
        assert dir_.find('臺中市北區邱厝北一巷27號') == '404015'
        # 復興三巷 is in the directory, so it isn't 復興巷
        assert dir_.find('高雄市旗津區復興三巷17之1號') == '805003'
        assert dir_.find('高雄市旗津區復興三巷17號') == '80500'

        # a named lane is within the ranges of the road, not 60號
        assert dir_.find('臺中市大肚區大東里26鄰仁德路六六東一巷9弄1號') == '432011'
        assert dir_.find('臺中市大肚區仁德路60號') == '432311'

        # floors, including the basement ones
        assert dir_.find('臺中市南區樹義里40鄰復興路一段271號二樓') == '402021'
        assert dir_.find('臺中市南區復興路一段271號地下1樓') == '402021'
        assert dir_.find('臺中市南區復興路一段271號3樓') == '402026'
    finally:
        dir_.close()

def test_rule_init_bare_subno():

    # N附號 is the sub-numbers of N, the same as N附號全
    rule = Rule('臺中市西區五權路1附號', '臺中市西區五權路')
    assert rule.tokens[-1] == ('1', '', '', '號')
    assert rule.rule_tokens == {'附號全'}

def test_find_lane_named_after_no():

    # 七二北巷 is a lane by the number 72 of the road; confirmed against Chunghwa
    # Post's API (issue #5)

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
432011,臺中市,大肚區,沙田路二段,雙   2巷至 100號
432003,臺中市,大肚區,沙田路二段,102巷全
432011,臺中市,大肚區,沙田路二段,雙 104號至 130號
432607,臺中市,大肚區,瑞井路,56號至  56之   6號
432007,臺中市,大肚區,瑞井路,連   2號至 168號
432608,臺中市,大肚區,遊園路一段,76之   1號至之  10號
432008,臺中市,大肚區,遊園路一段,雙   8號至 146號
432009,臺中市,大肚區,遊園路一段,雙 150巷以上
428001,臺中市,大雅區,民族街,147巷全
428009,臺中市,大雅區,民族街,149巷全
428001,臺中市,大雅區,民族街１４７北三巷,連  24號以下
428009,臺中市,大雅區,民族街１４７北三巷,25號至  25之   2號''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        for addr_str, zipcode in [
            ('臺中市大肚區瑞井里13鄰遊園路一段七二北巷4弄2之1號', '432008'),
            ('臺中市大肚區遊園路一段七二北巷4弄12號', '432008'),
            ('臺中市大肚區遊園路一段七十二北巷4弄12號', '432008'),
            ('臺中市大肚區遊園路一段72北巷4弄12號', '432008'),
            ('臺中市大肚區遊園路一段一五二北三巷4號', '432009'),
            ('臺中市大肚區瑞井里3鄰瑞井路六二西巷16弄7號', '432007'),
            ('臺中市大肚區瑞井里3鄰瑞井路六二西巷3號', '432007'),
            # 102北巷 is of 102巷, not of the ranges next to it
            ('臺中市大肚區新興里7鄰沙田路二段一0二北巷13弄1號', '432003'),
            ('臺中市大肚區新興里7鄰沙田路二段一〇二北巷23號', '432003'),
            # a lane in the directory has its own rules
            ('臺中市大雅區民族街147北三巷25之3號', '42800'),
            ('臺中市大雅區三和里民族街147北三巷25之3號', '42800'),
            # a digit alone may just be a name
            ('臺中市大肚區遊園路一段八北巷4弄12號', '432'),
        ]:
            assert dir_.find(addr_str) == zipcode, addr_str
    finally:
        dir_.close()

def test_address_normalize_dash_section():

    # 一 of a section may be written as a dash
    for dash in '―—─':
        assert Address.normalize(f'美村路{dash}段564巷7號') == '美村路1段564巷7號'
    # but - is 之
    assert Address.normalize('美村路1段5-1號') == '美村路1段5之1號'

def test_find_bare_subno():

    # The 1之N號 of 五權路 are within 1附號, confirmed against Chunghwa Post's
    # query system.

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
403612,臺中市,西區,五權路,1之  67號
403028,臺中市,西區,五權路,1附號
403010,臺中市,西區,五權路,單   9號至 205之   1號''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        assert dir_.find('臺中市西區公民里29鄰五權路1之44號') == '403028'
        assert dir_.find('臺中市西區公舘里10鄰五權路1之198號') == '403028'
        assert dir_.find('臺中市西區公民里28鄰五權路1之44之1號') == '403028'
        assert dir_.find('臺中市西區公民里28鄰五權路1之42巷1號') == '403028'
        # the sub-number named by its own rule goes first
        assert dir_.find('臺中市西區五權路1之67號') == '403612'
        # 1附號 doesn't cover 1號 itself
        assert dir_.find('臺中市西區五權路1號') == '403'
        assert dir_.find('臺中市西區五權路9號') == '403010'
    finally:
        dir_.close()

def test_find_named_part_not_within_subno_rule():

    # A rule of the sub-numbers of a number, e.g., 75附號, doesn't cover
    # a named part after the road.

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
720003,臺南市,官田區,二鎮,75附號
720007,臺南市,官田區,二鎮,全
831673,高雄市,大寮區,拷潭路,163附號
831128,高雄市,大寮區,拷潭路,單  25號以上
831128,高雄市,大寮區,拷潭路,雙  2號以上''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        assert dir_.find('臺南市官田區二鎮75之1號') == '720003'
        assert dir_.find('臺南市官田區二鎮甲乙巷75號') == '720007'
        assert dir_.find('高雄市大寮區拷潭路163之1號') == '831673'
        assert dir_.find('高雄市大寮區拷潭路甲乙巷163號') == '831128'
    finally:
        dir_.close()

def test_find_village_without_li():

    # A village written without its 里 sticks to the 鄰, e.g., 達卡努瓦3鄰
    # is tokenized as 達卡努瓦3 and 鄰; it is dropped as a 鄰.

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
849001,高雄市,那瑪夏區,秀嶺巷,全
849002,高雄市,那瑪夏區,其他路,全
435059,臺中市,梧棲區,梧棲路德鄰巷,全
435099,臺中市,梧棲區,其他路,全''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        assert dir_.find('高雄市那瑪夏區達卡努瓦3鄰秀嶺巷209之8號') == '849001'
        assert dir_.find('高雄市那瑪夏區達卡努瓦三鄰秀嶺巷209之8號') == '849001'
        assert dir_.find('高雄市那瑪夏區達卡努瓦里3鄰秀嶺巷209之8號') == '849001'
        # 德鄰巷 isn't a 鄰
        assert dir_.find('臺中市梧棲區梧棲路德鄰巷1號') == '435059'
    finally:
        dir_.close()

def test_find_village_name_with_unit_char():

    # The 街 of 頂街里 is a unit char, so 頂街里 is tokenized as 頂街 and
    # 里...; it is still the village after the district.

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
432001,臺中市,大肚區,福利路,連 110號至 250號
432099,臺中市,大肚區,其他路,全
523002,彰化縣,溪州鄉,民生路一段,村頭巷全
523001,彰化縣,溪州鄉,民生路一段,全''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        assert dir_.find('臺中市大肚區頂街里1鄰福利路250號') == '432001'
        assert dir_.find('臺中市大肚區頂街里福利路250號') == '432001'
        # 村頭巷 after a road isn't a village
        assert dir_.find('彰化縣溪州鄉民生路一段村頭巷1號') == '523002'
    finally:
        dir_.close()

def test_rejoin_village_by_name_length():

    # A village has at least 3 chars with its 村 or 里, except 東村 and 西村,
    # and at most 5 chars (issue #6).

    def rejoin(addr_str):
        return [''.join(token) for token in Directory.rejoin_village(Address.tokenize(addr_str))]

    # 大里 is too short for a village, so it is 大里里
    assert rejoin('臺中市大里區大里里6鄰中興路二段1號') == ['臺中市', '大里區', '大里里', '6鄰', '中興路', '2段', '1號']
    assert rejoin('臺南市新市區新市里中山路1號') == ['臺南市', '新市區', '新市里', '中山路', '1號']
    assert rejoin('大里區大里里中興路1號') == ['大里區', '大里里', '中興路', '1號']
    assert rejoin('高雄市橋頭區五里林里1鄰1號') == ['高雄市', '橋頭區', '五里林里', '1鄰', '1號']
    # 仕和里 is long enough, so the 里 after it is of the road
    assert rejoin('高雄市橋頭區仕和里里林西路1號') == ['高雄市', '橋頭區', '仕和里', '里林西路', '1號']
    assert rejoin('臺中市大里區大里里里仁路1號') == ['臺中市', '大里區', '大里里', '里仁路', '1號']
    # 東村 is a village
    assert rejoin('苗栗縣南庄鄉東村1鄰東江1號')[2:4] == ['東村', '1鄰']
    # a road isn't a village
    for addr_str in ('臺中市大里區大里路中里巷1號', '臺中市東區大里街1號'):
        assert rejoin(addr_str) == [''.join(token) for token in Address.tokenize(addr_str)]

def test_find_village_by_name_length():

    # confirmed against Chunghwa Post's API

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
412002,臺中市,大里區,中興路二段,全
412099,臺中市,大里區,其他路,全
744002,臺南市,新市區,中山路,全
744009,臺南市,新市區,中正路,全
825004,高雄市,橋頭區,里林西路,全
825099,高雄市,橋頭區,其他路,全''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        assert dir_.find('臺中市大里區大里里中興路二段1號') == '412002'
        assert dir_.find('臺南市新市區新市里中山路1號') == '744002'
        assert dir_.find('臺南市新市區新市里1鄰中正路100號') == '744009'
        assert dir_.find('高雄市橋頭區仕和里里林西路1號') == '825004'
    finally:
        dir_.close()

def test_find_village_before_road_named_with_hao():

    # 三號路 is tokenized as 3號 and 路, so its 3號 isn't a house number right
    # after the village, and the village isn't a place (issue #6)

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
521002,彰化縣,北斗鎮,三號路,全
521032,彰化縣,北斗鎮,新市街,全
523005,彰化縣,埤頭鄉,七號巷,全
523008,彰化縣,埤頭鄉,六號巷,全
523001,彰化縣,埤頭鄉,大湖,連 1號至 9號
523002,彰化縣,埤頭鄉,大湖,連 10號以上''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        for addr_str, zipcode in [
            ('彰化縣北斗鎮三號路1號', '521002'),
            ('彰化縣北斗鎮新市里三號路1號', '521002'),
            ('彰化縣北斗鎮新市里1鄰三號路1號', '521002'),
            ('彰化縣北斗鎮新市里三號路', '521002'),
            ('彰化縣北斗鎮新市里三號路25之3號3樓', '521002'),
            ('彰化縣埤頭鄉合興村七號巷8號', '523005'),
            ('彰化縣埤頭鄉合興村六號巷8號', '523008'),
            # the 3號 right after 大湖村 is a house number of 大湖
            ('彰化縣埤頭鄉大湖村3號', '523001'),
            ('彰化縣埤頭鄉大湖村12號', '523002'),
        ]:
            assert dir_.find(addr_str) == zipcode, addr_str
    finally:
        dir_.close()

def test_find_village_before_lane_without_no():

    # no rule matches without a house number, but the lane itself is known

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
402010,臺中市,南區,下橋一巷,全
402020,臺中市,南區,下橋六巷,全''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        assert dir_.find('臺中市南區下橋六巷') == '402020'
        assert dir_.find('臺中市南區樹義里下橋六巷') == '402020'
        assert dir_.find('臺中市南區樹義里5鄰下橋六巷') == '402020'
    finally:
        dir_.close()

def test_find_village_before_numbered_lane_in_directory():

    # 復興三巷 is in the directory, so it isn't 復興巷, with or without a village

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
805003,高雄市,旗津區,復興三巷,單  15號以下
805002,高雄市,旗津區,復興三巷,單  21號至  23號
805002,高雄市,旗津區,復興巷,全''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        for village in ('', '中山里', '中山里5鄰'):
            assert dir_.find(f'高雄市旗津區{village}復興三巷25號') == '80500'
            assert dir_.find(f'高雄市旗津區{village}復興三巷') == '80500'
            assert dir_.find(f'高雄市旗津區{village}復興三巷15號') == '805003'
            # 復興九巷 isn't in the directory
            assert dir_.find(f'高雄市旗津區{village}復興九巷1號') == '805002'
    finally:
        dir_.close()

def test_address_normalize_attached_no():

    # 附N is a sub-number, the same as 之N
    assert Address.normalize('內厝路87附1號') == '內厝路87之1號'
    assert Address.normalize('鼓山三路100之4附1號') == '鼓山3路100之4之1號'
    assert Address.tokenize('中洲二路64之5附1號') == [('', '', '中洲2', '路'), ('64', '之5', '', '號')]
    # the rule tokens are unchanged
    assert Address.normalize('1附號') == '1附號'
    assert Address.normalize('1號含附號') == '1號含附號'
    assert Rule('雙 64號含附號').rule_tokens == {'雙', '含附號'}

def test_find_attached_no():

    # confirmed against Chunghwa Post's API, which writes 87之1號 as 87附1號

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
805005,高雄市,旗津區,中洲二路,單 149號以下
805006,高雄市,旗津區,中洲二路,單 151號至 181號
805005,高雄市,旗津區,中洲二路,雙 248號以下
831125,高雄市,大寮區,內厝路,全
831099,高雄市,大寮區,其他路,全
804013,高雄市,鼓山區,鼓山三路,雙   6巷至 112號
804053,高雄市,鼓山區,鼓山三路,雙 114號至 268號''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        assert dir_.find('80500高雄市旗津區中洲里3鄰中洲二路64之5附1號') == '805005'
        assert dir_.find('高雄市大寮區永芳里18鄰內厝路87附1號') == '831125'
        assert dir_.find('8040高雄市鼓山區建國里15鄰鼓山三路100之4附1號') == '804013'
    finally:
        dir_.close()

def test_address_normalize_leading_zipcode():

    # a ZIP code written before the address is dropped
    assert Address.normalize('116臺北市文山區下崙路33巷8號') == '臺北市文山區下崙路33巷8號'
    assert Address.normalize('1臺北市文山區') == '臺北市文山區'
    assert Address.normalize('11臺北市文山區') == '臺北市文山區'
    assert Address.normalize('1160臺北市文山區') == '臺北市文山區'
    assert Address.normalize('11601臺北市文山區') == '臺北市文山區'
    assert Address.normalize('116006臺北市文山區') == '臺北市文山區'
    assert Address.normalize('1160061臺北市文山區') == '臺北市文山區'
    assert Address.normalize('１１６ 台北市文山區') == '臺北市文山區'
    # the address without a ZIP code is unchanged
    assert Address.normalize('臺北市文山區下崙路33巷8號') == '臺北市文山區下崙路33巷8號'
    # a number of the address isn't a ZIP code
    assert Address.normalize('271號3樓') == '271號3樓'
    assert Address.normalize('100巷2號') == '100巷2號'
    assert Address.normalize('100之1號') == '100之1號'
    assert Address.normalize('87附1號') == '87之1號'
    assert Address.normalize('1附號') == '1附號'
    assert Rule('271號地下 3樓至 2樓').tokens[0] == ('271', '', '', '號')

def test_find_leading_zipcode():

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
116006,臺北市,文山區,下崙路,全
116099,臺北市,文山區,其他路,全''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)

    try:
        assert dir_.find('116臺北市文山區下崙路33巷8號') == '116006'
        assert dir_.find('11臺北市文山區下崙路33巷8號') == '116006'
        assert dir_.find('1160臺北市文山區下崙路33巷8號') == '116006'
        assert dir_.find('11600臺北市文山區下崙路33巷8號') == '116006'
        assert dir_.find('116006臺北市文山區下崙路33巷8號') == '116006'
        assert dir_.find('11600612臺北市文山區下崙路33巷8號') == '116006'
        assert dir_.find('116 台北市文山區下崙路33巷8號') == '116006'
        assert dir_.find('臺北市文山區下崙路33巷8號') == '116006'
    finally:
        dir_.close()

import importlib.util
from pathlib import Path

import pytest

def load_chp_api():
    spec = importlib.util.spec_from_file_location(
        'chp_api', Path(__file__).parent / 'scripts' / 'chp_api.py'
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def test_chp_api_parse_config():

    chp_api = load_chp_api()

    # the URL has a default
    config = chp_api.parse_config({'CHP_API_KEY': 'secret-key'})
    assert config.url == chp_api.DEFAULT_URL
    assert config.key == 'secret-key'
    assert config.timeout == chp_api.DEFAULT_TIMEOUT

    config = chp_api.parse_config({
        'CHP_API_URL': 'https://example.invalid/api/',
        'CHP_API_KEY': 'secret-key',
        'CHP_API_TIMEOUT': '2.5',
    })
    assert config.url == 'https://example.invalid/api'
    assert config.timeout == 2.5

    # the URL of an action, as the post office shows it, works too
    for action in ('GetPostAddrNo', 'GetPostAddr'):
        config = chp_api.parse_config({
            'CHP_API_URL': f'{chp_api.DEFAULT_URL}/{action}',
            'CHP_API_KEY': 'secret-key',
        })
        assert config.url == chp_api.DEFAULT_URL

    # the key is never shown
    assert 'secret-key' not in repr(config)
    assert chp_api.mask('secret-key-of-a-long-jwt') == 'se********wt'
    assert chp_api.mask('abc') == '***'

def test_chp_api_parse_config_bad():

    chp_api = load_chp_api()

    with pytest.raises(ValueError, match='CHP_API_KEY is not set'):
        chp_api.parse_config({})

    # every bad setting is named at once
    with pytest.raises(ValueError, match='https.*CHP_API_KEY is not set'):
        chp_api.parse_config({'CHP_API_URL': 'http://example.invalid/api'})

    for timeout in ('0', '-1', 'abc', 'nan', 'inf'):
        with pytest.raises(ValueError, match='CHP_API_TIMEOUT'):
            chp_api.parse_config({'CHP_API_KEY': 'k', 'CHP_API_TIMEOUT': timeout})

    # the error doesn't leak the key
    with pytest.raises(ValueError) as e:
        chp_api.parse_config({'CHP_API_URL': 'ftp://x', 'CHP_API_KEY': 'secret-key'})
    assert 'secret-key' not in str(e.value)

class FakeResponse:

    def __init__(self, body):
        self.body = body

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

def fake_urlopen(body=None, error=None):
    # a fake urlopen which records the requests; no request is really sent

    requests = []

    def urlopen(request, timeout):
        requests.append((request, timeout))
        if error is not None:
            raise error
        return FakeResponse(body)

    urlopen.requests = requests
    return urlopen

def test_chp_api_get_post_addr_no():

    import json
    import urllib.parse

    chp_api = load_chp_api()
    config = chp_api.parse_config({'CHP_API_KEY': 'secret-key', 'CHP_API_TIMEOUT': '3'})

    # the example of the post office
    urlopen = fake_urlopen(json.dumps({
        'status': 'OK',
        'message': '',
        'result': {
            'ZipCode': 106001,
            'PostAddr': '106001臺北市大安區光明里1鄰金山南路二段2號六樓之4',
            'PostAddrNo': 1060209952,
        },
    }).encode('utf-8'))

    found = chp_api.get_post_addr_no(config, '臺北市大安區金山南路２段２號６樓之四', urlopen=urlopen)
    assert found == chp_api.PostAddrNo(
        zipcode='106001',
        post_addr='106001臺北市大安區光明里1鄰金山南路二段2號六樓之4',
        post_addr_no='1060209952',
    )

    # POST with the parameters in the query string
    request, timeout = urlopen.requests[0]
    assert request.get_method() == 'POST'
    assert timeout == 3.0
    url = urllib.parse.urlsplit(request.full_url)
    assert f'{url.scheme}://{url.netloc}{url.path}' == chp_api.DEFAULT_URL+'/GetPostAddrNo'
    assert urllib.parse.parse_qs(url.query) == {
        'Address': ['臺北市大安區金山南路２段２號６樓之四'],
        'isStandard': ['1'],
        'APIKey': ['secret-key'],
    }

    with pytest.raises(ValueError):
        chp_api.get_post_addr_no(config, ' ', urlopen=urlopen)

def test_chp_api_get_post_addr():

    import json
    import urllib.parse

    chp_api = load_chp_api()
    config = chp_api.parse_config({'CHP_API_KEY': 'secret-key'})

    # the example of the post office, which names the address Address
    urlopen = fake_urlopen(json.dumps({
        'status': 'OK',
        'message': '',
        'result': {
            'ZipCode': '106001',
            'Address': '106001臺北市大安區光明里1鄰金山南路二段2號六樓之4',
            'Longitude': '121.527066472',
            'Latitude': 25.0338194901,
            'X': 303188,
            'Y': 2769627,
        },
    }).encode('utf-8'))

    found = chp_api.get_post_addr(config, 1060209952, coordinate=True, urlopen=urlopen)
    assert found == chp_api.PostAddr(
        zipcode='106001',
        post_addr='106001臺北市大安區光明里1鄰金山南路二段2號六樓之4',
        longitude=121.527066472,
        latitude=25.0338194901,
        x=303188.0,
        y=2769627.0,
    )

    request, _ = urlopen.requests[0]
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(request.full_url).query)
    assert query == {'PostAddrNo': ['1060209952'], 'Coordinate': ['1'], 'APIKey': ['secret-key']}

    with pytest.raises(ValueError):
        chp_api.get_post_addr(config, '10602-09952', urlopen=urlopen)

def test_chp_api_errors():

    import urllib.error

    chp_api = load_chp_api()
    config = chp_api.parse_config({'CHP_API_KEY': 'secret-key'})

    http_error = urllib.error.HTTPError(
        chp_api.DEFAULT_URL+'/GetPostAddrNo?APIKey=secret-key', 403, 'Forbidden', {}, io.BytesIO()
    )

    cases = [
        (fake_urlopen(b'{"status": "ERROR", "message": "APIKey error", "result": null}'), 'APIKey error'),
        (fake_urlopen(b'{"status": "OK", "message": ""}'), 'no result'),
        (fake_urlopen(b'<html>busy</html>'), 'not JSON'),
        (fake_urlopen(b'[]'), 'unexpected response'),
        (fake_urlopen(error=http_error), 'HTTP 403'),
        (fake_urlopen(error=urllib.error.URLError('timed out')), 'cannot reach'),
        (fake_urlopen(error=TimeoutError('timed out')), 'cannot reach'),
    ]

    for urlopen, message in cases:
        with pytest.raises(chp_api.ChpApiError, match=message) as e:
            chp_api.get_post_addr_no(config, '臺北市大安區金山南路2段2號', urlopen=urlopen)
        # the key, which is a part of the URL, never leaks
        assert 'secret-key' not in str(e.value)
        assert e.value.__cause__ is None

    # the response held by an HTTP error is closed
    assert http_error.fp.closed

def test_chp_api_load_config(tmp_path, monkeypatch):

    pytest.importorskip('dotenv')
    chp_api = load_chp_api()

    for name in ('CHP_API_URL', 'CHP_API_KEY', 'CHP_API_TIMEOUT'):
        monkeypatch.delenv(name, raising=False)

    env_path = tmp_path / '.env'
    env_path.write_text('CHP_API_KEY=from-file\n', encoding='utf-8')
    assert chp_api.load_config(env_path).key == 'from-file'

    # the environment wins over the .env
    monkeypatch.setenv('CHP_API_KEY', 'from-env')
    assert chp_api.load_config(env_path).key == 'from-env'

def run_web_server(monkeypatch, run_name):
    '''Run the script of the web demo without listening, and return its globals
    and the arguments of Flask.run.'''

    flask = pytest.importorskip('flask')
    import runpy

    run_args = []
    monkeypatch.setattr(flask.Flask, 'run', lambda self, *args, **kargs: run_args.append((args, kargs)))
    path = Path(__file__).parent/'web'/'zipcodetw_server.py'

    return runpy.run_path(str(path), run_name=run_name), run_args

def test_web_api_find(monkeypatch):

    import zipcodetw

    chp_csv_lines = io.StringIO('''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
110204,臺北市,信義區,市府路,1號''')

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(chp_csv_lines)
    monkeypatch.setattr(zipcodetw, 'find', dir_.find)

    try:
        client = run_web_server(monkeypatch, 'zipcodetw_server')[0]['app'].test_client()
        response = client.get('/api/find', query_string={'address': '臺北市信義區市府路1號'})
        assert response.get_json() == {'result': '110204'}
        # without an address, it is the same as an empty one
        for query_string in ({}, {'address': ''}):
            response = client.get('/api/find', query_string=query_string)
            assert response.status_code == 200
            assert response.get_json() == {'result': ''}
    finally:
        dir_.close()

def test_web_server_not_in_debug_mode(monkeypatch):

    # the debugger of Flask lets anyone who reaches it run code
    _, run_args = run_web_server(monkeypatch, '__main__')
    assert len(run_args) == 1
    args, kargs = run_args[0]
    assert len(args) < 3 and not kargs.get('debug')

DIRECTORY_CSV = '''郵遞區號,縣市名稱,鄉鎮市區,原始路名,投遞範圍
110001,臺北市,信義區,市府路,單   1號至   9號
110002,臺北市,信義區,市府路,雙   2號以上
110003,臺北市,信義區,市府路,5號
110004,臺北市,信義區,松仁路,全
110005,臺北市,信義區,松仁路,7號地下 3樓至 1樓'''

def make_index(tmp_path):
    db_path = tmp_path/'index of 1#.db' # the path needs quoting in a URI
    Directory(str(db_path)).load_chp_csv(io.StringIO(DIRECTORY_CSV))
    return str(db_path)

def test_directory_file(tmp_path):

    dir_ = Directory(make_index(tmp_path))

    try:
        # the answers don't depend on what was asked before
        for _ in range(2):
            assert dir_.find('臺北市信義區市府路') == '11000'
            assert dir_.find('臺北市信義區市府路1號') == '110001'
            assert dir_.find('臺北市信義區市府路5號') == '110003'
            assert dir_.find('臺北市信義區市府路4號') == '110002'
            assert dir_.find('信義區市府路') == '11000'
            assert dir_.find('臺北市') == '11000'
            # a basement floor is a negative number
            assert dir_.find('臺北市信義區松仁路地下3樓') == '110004'
            assert dir_.find('臺北市信義區松仁路7號地下2樓') == '110005'
            assert dir_.find('') == ''

        # find sees what is loaded after it
        header = 'ZIPCODE,CITY,AREA,ROAD,SCOOP\n'
        dir_.load_override_csv(io.StringIO(header+'110009,臺北市,信義區,市府路,雙   2號以上'))
        assert dir_.find('臺北市信義區市府路4號') == '110009'
        dir_.load_chp_csv(io.StringIO(header+'110010,臺北市,信義區,基隆路,全'))
        assert dir_.find('臺北市信義區基隆路4號') == '110010'
        assert dir_.find('臺北市') == '1100'

        # it is opened again after closing
        dir_.close()
        assert dir_.find('臺北市信義區市府路1號') == '110001'
    finally:
        dir_.close()

def test_directory_without_index(tmp_path):

    import sqlite3

    # find doesn't leave an empty index
    db_path = tmp_path/'missing.db'
    with pytest.raises(sqlite3.OperationalError):
        Directory(str(db_path)).find('臺北市')
    assert not db_path.exists()

    # an index of an older version (no compiled table, or an older user_version)
    conn = sqlite3.connect(db_path)
    conn.execute('create table precise (addr_str text, rule_str text, zipcode text);')
    conn.close()
    with pytest.raises(RuntimeError, match='zipcodetw.builder'):
        Directory(str(db_path)).find('臺北市')

    conn = sqlite3.connect(db_path)
    conn.execute('create table compiled (addr_str text primary key, rules text) without rowid;')
    conn.close()
    with pytest.raises(RuntimeError, match='zipcodetw.builder'):
        Directory(str(db_path)).find('臺北市')

def test_directory_single_whole_rule_with_sub_lane():

    header = 'ZIPCODE,CITY,AREA,ROAD,SCOOP\n'
    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(io.StringIO(
        header+
        '110001,臺北市,信義區,甲路,全\n'+
        '110002,臺北市,信義區,甲路1巷,全\n'
    ))
    try:
        # bare road falls through to gradual common prefix
        assert dir_.find('臺北市信義區甲路') == '11000'
        # house number and named part match the road's 全 rule
        assert dir_.find('臺北市信義區甲路5號') == '110001'
        assert dir_.find('臺北市信義區甲路文中巷') == '110001'
        # the sub-lane matches its own 全 rule
        assert dir_.find('臺北市信義區甲路1巷5號') == '110002'
    finally:
        dir_.close()

def test_directory_limits_cache(tmp_path, monkeypatch):

    monkeypatch.setattr(Directory, 'MAX_AREAS', 2)
    monkeypatch.setattr(Directory, 'MAX_KEYS', 2)
    dir_ = Directory(make_index(tmp_path))

    try:
        for i in range(10):
            assert dir_.find(f'某{i}市某區某路1號') == ''
            assert dir_.find(f'某{i}市') == ''
            assert dir_.find('臺北市信義區市府路1號') == '110001'
        assert len(dir_._areas) <= 2 and len(dir_._zipcodes) <= 2 and len(dir_._rule_sets) <= 2
    finally:
        dir_.close()

def test_directory_in_threads(tmp_path):

    from concurrent.futures import ThreadPoolExecutor

    dir_ = Directory(make_index(tmp_path))
    expected = {
        '臺北市信義區市府路1號': '110001',
        '臺北市信義區市府路4號': '110002',
        '臺北市信義區松仁路7號': '110005',
        '信義區市府路': '11000',
        '某市某區某路1號': '',
    }
    addr_strs = list(expected)*200

    def find(addr_str):
        if addr_str == '某市某區某路1號':
            # let the other threads read the index again
            dir_._clear_cache()
        return dir_.find(addr_str)

    try:
        with ThreadPoolExecutor(8) as executor:
            assert list(executor.map(find, addr_strs)) == [expected[a] for a in addr_strs]
    finally:
        dir_.close()

needs_fork = pytest.mark.skipif(
    not hasattr(os, 'fork'),
    reason='needs os.fork'
)

@needs_fork
@pytest.mark.filterwarnings('ignore::DeprecationWarning')
def test_directory_after_fork(tmp_path):
    check_directory_after_fork(make_index(tmp_path))

@needs_fork
@pytest.mark.filterwarnings('ignore::DeprecationWarning')
def test_directory_in_memory_after_fork():

    dir_ = Directory(':memory:', keep_alive=True)
    dir_.load_chp_csv(io.StringIO(DIRECTORY_CSV))

    try:
        pid = os.fork()
        if pid == 0:
            is_ok = False
            try:
                is_ok = (
                    dir_.find('臺北市信義區市府路4號') == '110002' and
                    dir_.find('臺北市') == '11000'
                )
            finally:
                os._exit(0 if is_ok else 1)
        assert os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]) == 0
    finally:
        dir_.close()

@needs_fork
@pytest.mark.filterwarnings('ignore::DeprecationWarning')
def test_directory_nested_fork_and_errors(tmp_path):

    import sqlite3

    db_path = make_index(tmp_path)
    missing_path = tmp_path/'missing.db'
    old_path = tmp_path/'old.db'
    conn = sqlite3.connect(old_path)
    conn.execute('create table precise (addr_str text, rule_str text, zipcode text);')
    conn.close()

    dir_ = Directory(db_path)
    try:
        assert dir_.find('臺北市信義區市府路1號') == '110001'
        pid = os.fork()
        if pid == 0:
            is_ok = False
            try:
                dir_._clear_cache()
                assert dir_.find('臺北市信義區市府路4號') == '110002'
                assert dir_.find('臺北市') == '11000'
                dir_.close()
                assert dir_.find('臺北市信義區市府路5號') == '110003'

                # errors in a forked child behave the same as in the parent
                try:
                    Directory(str(missing_path)).find('臺北市')
                except sqlite3.OperationalError:
                    pass
                else:
                    raise AssertionError('expected OperationalError')

                try:
                    Directory(str(old_path)).find('臺北市')
                except RuntimeError:
                    pass
                else:
                    raise AssertionError('expected RuntimeError')

                # a second fork from the forked child works as well
                gpid = os.fork()
                if gpid == 0:
                    gok = False
                    try:
                        dir_._clear_cache()
                        gok = dir_.find('臺北市信義區市府路4號') == '110002'
                        dir_.close()
                    finally:
                        os._exit(0 if gok else 1)
                assert os.waitstatus_to_exitcode(os.waitpid(gpid, 0)[1]) == 0
                dir_.close()
                is_ok = True
            finally:
                os._exit(0 if is_ok else 1)
        assert os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]) == 0
    finally:
        dir_.close()

def check_directory_after_fork(db_path):

    import signal
    import threading

    dir_ = Directory(db_path)
    locked, done = threading.Event(), threading.Event()

    def hold_lock():
        with dir_.lock:
            locked.set()
            done.wait()

    try:
        assert dir_.find('臺北市信義區市府路1號') == '110001'
        conn = dir_.conn

        # the lock is held by a thread which the child doesn't have
        thread = threading.Thread(target=hold_lock)
        thread.start()
        locked.wait()

        pid = os.fork()
        if pid == 0:
            # the child must not use the connection of the parent
            is_ok = False
            try:
                signal.alarm(10) # rather than waiting for the lock forever
                dir_._clear_cache()
                is_ok = dir_.find('臺北市信義區市府路4號') == '110002' and dir_.conn is not conn
            finally:
                os._exit(0 if is_ok else 1)

        done.set()
        thread.join()
        assert os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]) == 0
        dir_._clear_cache()
        assert dir_.find('臺北市信義區市府路4號') == '110002'
        assert dir_.conn is conn
    finally:
        done.set()
        dir_.close()

#!/usr/bin/env python
'''A client of Chunghwa Post's Web API (全國標準郵遞地址服務平臺), which
is used to look up the addresses that the rules of the directory don't
cover. See https://nsda.post.gov.tw/Frontend/WebAPIService/

CHP_API_URL is the base URL shared by both actions, e.g.,
https://nsda.post.gov.tw/StandardAddress_Public_Api/Api/OpenAPI, which
becomes .../OpenAPI/GetPostAddrNo (by address) and .../OpenAPI/GetPostAddr
(by address code). The URL of an action is accepted too.

The API key is only for a member and is bound to the IP registered with it.
The settings come from the environment, or from the .env at the repo root
(see .env.example). It needs python-dotenv: pip install python-dotenv

    python scripts/chp_api.py --check
    python scripts/chp_api.py ADDRESS ...
'''

import json
import math
import os
import socket
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

ENV_PATH = Path(__file__).resolve().parent.parent / '.env'

DEFAULT_URL = 'https://nsda.post.gov.tw/StandardAddress_Public_Api/Api/OpenAPI'
DEFAULT_TIMEOUT = 10.0

ACTIONS = ('GetPostAddrNo', 'GetPostAddr')

class ChpApiError(Exception):
    '''The API can't be reached or it answers an error. The message never
    has the API key, which is a part of the request URL.'''

@dataclass(frozen=True)
class ChpApiConfig:
    url: str
    key: str
    timeout: float = DEFAULT_TIMEOUT

    def __repr__(self):
        # never show the key, e.g., in a traceback or a log
        return f'ChpApiConfig(url={self.url!r}, key={mask(self.key)!r}, timeout={self.timeout!r})'

@dataclass(frozen=True)
class PostAddrNo:
    '''The result of GetPostAddrNo (標準郵遞地址, 以地址查詢).'''
    zipcode: str
    post_addr: str
    # empty if the post office doesn't have the address (isStandard=1)
    post_addr_no: str

@dataclass(frozen=True)
class PostAddr:
    '''The result of GetPostAddr (標準郵遞地址, 以地址碼查詢).'''
    zipcode: str
    post_addr: str
    # WGS84 in degrees and TWD97 in meters; None if not asked for
    longitude: float | None = None
    latitude: float | None = None
    x: float | None = None
    y: float | None = None

def mask(secret):
    # a fixed length, since the key (a JWT) is long
    if len(secret) <= 8:
        return '*' * len(secret)
    return secret[:2] + '********' + secret[-2:]

def parse_config(env):
    '''Validate the settings in a mapping, e.g., os.environ, and return a
    ChpApiConfig; raise ValueError naming every bad setting.'''

    errors = []

    url = env.get('CHP_API_URL', '').strip().rstrip('/') or DEFAULT_URL
    # the URL of an action, as the post office shows it, is accepted too
    for action in ACTIONS:
        if url.endswith('/'+action):
            url = url[:-len(action)-1]
            break
    parsed_url = urllib.parse.urlparse(url)
    if parsed_url.scheme != 'https' or not parsed_url.netloc:
        errors.append(f'CHP_API_URL must be an https URL: {url!r}')

    key = env.get('CHP_API_KEY', '').strip()
    if not key:
        errors.append('CHP_API_KEY is not set')

    timeout_str = env.get('CHP_API_TIMEOUT', '').strip()
    timeout = DEFAULT_TIMEOUT
    if timeout_str:
        try:
            timeout = float(timeout_str)
        except ValueError:
            timeout = None
        # NaN and inf are not valid timeouts either
        if timeout is None or not 0 < timeout < math.inf:
            errors.append(f'CHP_API_TIMEOUT must be a positive number of seconds: {timeout_str!r}')

    if errors:
        raise ValueError('bad settings of the Chunghwa Post API: ' + '; '.join(errors))

    return ChpApiConfig(url=url, key=key, timeout=timeout)

def load_config(env_path=ENV_PATH):
    '''Load the .env, if any, into the environment and return the settings.
    A variable already in the environment wins over the one in the .env.'''

    from dotenv import load_dotenv

    load_dotenv(env_path)
    return parse_config(os.environ)

def call(config, action, params, urlopen=urllib.request.urlopen):
    '''POST to an action of the API with the parameters in the query string,
    as the post office's guide does, and return its result object.'''

    query = urllib.parse.urlencode({**params, 'APIKey': config.key})
    request = urllib.request.Request(f'{config.url}/{action}?{query}', data=b'', method='POST')

    try:
        with urlopen(request, timeout=config.timeout) as response:
            body = response.read()
    except urllib.error.HTTPError as e:
        # it holds the response, which must be closed
        e.close()
        # 401 or 403 may mean a wrong key or an IP which isn't registered
        raise ChpApiError(f'{action}: HTTP {e.code} {e.reason}') from None
    except (urllib.error.URLError, socket.timeout, TimeoutError) as e:
        reason = getattr(e, 'reason', e)
        raise ChpApiError(f'{action}: cannot reach the API: {reason}') from None

    try:
        payload = json.loads(body.decode('utf-8-sig'))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ChpApiError(f'{action}: the response is not JSON: {body[:200]!r}') from None

    if not isinstance(payload, dict):
        raise ChpApiError(f'{action}: unexpected response: {payload!r}')

    if payload.get('status') != 'OK':
        raise ChpApiError(f'{action}: {payload.get("status")!r}: {payload.get("message") or "no message"}')

    result = payload.get('result')
    if not isinstance(result, dict):
        raise ChpApiError(f'{action}: no result in the response: {payload!r}')

    return result

def to_str(value):
    return '' if value is None else str(value).strip()

def to_float(value):
    if value in (None, ''):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        raise ChpApiError(f'not a number: {value!r}') from None

def get_post_addr_no(config, address, is_standard=True, urlopen=urllib.request.urlopen):
    '''Look up an address (GetPostAddrNo). If is_standard, the address is
    compared with the addresses the post office has, and the address code
    is empty if it doesn't have the address.'''

    if not address.strip():
        raise ValueError('the address is empty')

    result = call(config, 'GetPostAddrNo', {
        'Address': address,
        'isStandard': int(is_standard),
    }, urlopen=urlopen)

    return PostAddrNo(
        zipcode=to_str(result.get('ZipCode')),
        post_addr=to_str(result.get('PostAddr')),
        post_addr_no=to_str(result.get('PostAddrNo')),
    )

def get_post_addr(config, post_addr_no, coordinate=False, urlopen=urllib.request.urlopen):
    '''Look up an address code (GetPostAddr), e.g., 1060209952; the
    coordinates are returned if coordinate is true.'''

    post_addr_no = str(post_addr_no).strip()
    if not post_addr_no.isdigit():
        raise ValueError(f'the address code must be digits: {post_addr_no!r}')

    result = call(config, 'GetPostAddr', {
        'PostAddrNo': post_addr_no,
        'Coordinate': int(coordinate),
    }, urlopen=urlopen)

    return PostAddr(
        zipcode=to_str(result.get('ZipCode')),
        # the guide shows both PostAddr and Address
        post_addr=to_str(result.get('PostAddr', result.get('Address'))),
        longitude=to_float(result.get('Longitude')),
        latitude=to_float(result.get('Latitude')),
        x=to_float(result.get('X')),
        y=to_float(result.get('Y')),
    )

def main(argv):

    args = argv[1:]
    if not args:
        print(__doc__.strip())
        return 2

    try:
        config = load_config()
    except ValueError as e:
        print(e, file=sys.stderr)
        print(f'Set them in {ENV_PATH} (see .env.example).', file=sys.stderr)
        return 1

    if args == ['--check']:
        print(f'.env:    {ENV_PATH} ({"found" if ENV_PATH.exists() else "not found"})')
        print(f'url:     {config.url}')
        for action in ACTIONS:
            print(f'         {config.url}/{action}')
        print(f'key:     {mask(config.key)}')
        print(f'timeout: {config.timeout}s')
        return 0

    # compare the post office's answer with zipcodetw's
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    import zipcodetw

    status = 0
    print('address\tpost office\tzipcodetw\tstandard address')
    for address in args:
        try:
            found = get_post_addr_no(config, address)
        except (ChpApiError, ValueError) as e:
            print(f'{address}: {e}', file=sys.stderr)
            status = 1
            continue
        print(f'{address}\t{found.zipcode}\t{zipcodetw.find(address)}\t{found.post_addr}')

    return status

if __name__ == '__main__':
    sys.exit(main(sys.argv))

from __future__ import annotations

import ipaddress
import re

_ALLOWED = re.compile(r"(?:[A-Za-z0-9\-._~!$&'()*+,;=:/?#\[\]@]|%[0-9A-Fa-f]{2})*\Z")
_SCHEME = re.compile(r'[A-Za-z][A-Za-z0-9+.-]*\Z')
_IPV6_CHARS = re.compile(r'[0-9A-Fa-f:.]+\Z')
_FUTURE = re.compile(r"[vV][0-9A-Fa-f]+\.[A-Za-z0-9\-._~!$&'()*+,;=:]+\Z")


def _is_valid_ipv6(host: str) -> bool:
    if not _IPV6_CHARS.fullmatch(host):
        return False
    try:
        ipaddress.IPv6Address(host)
    except ValueError:
        return False
    return True

def classify_uri_reference(value: str) -> str:
    if not value:
        return 'empty'
    if not _ALLOWED.fullmatch(value) or value.count('#') > 1:
        return 'invalid'
    base = value.split('#', 1)[0].split('?', 1)[0]
    suffix = value[len(base):]
    if '[' in suffix or ']' in suffix:
        return 'invalid'
    scheme = False
    first = base.split('/', 1)[0]
    if ':' in first:
        name, base = base.split(':', 1)
        if not _SCHEME.fullmatch(name):
            return 'invalid'
        scheme = True
    if base.startswith('//'):
        authority, _, path = base[2:].partition('/')
        if authority.count('@') > 1:
            return 'invalid'
        if '@' in authority:
            user, authority = authority.split('@')
            if '[' in user or ']' in user:
                return 'invalid'
        if authority.startswith('['):
            end = authority.find(']')
            if end < 0:
                return 'invalid'
            host, rest = authority[1:end], authority[end + 1:]
            if not (_is_valid_ipv6(host) or _FUTURE.fullmatch(host)) or (rest and not re.fullmatch(r':[0-9]*', rest)):
                return 'invalid'
        elif '[' in authority or ']' in authority or authority.count(':') > 1 or (':' in authority and not re.fullmatch(r'[0-9]*', authority.split(':')[1])):
            return 'invalid'
        if '[' in path or ']' in path:
            return 'invalid'
    elif '[' in base or ']' in base:
        return 'invalid'
    return 'absolute' if scheme else ('root_relative' if value.startswith('/') and not value.startswith('//') else 'non_root_relative')

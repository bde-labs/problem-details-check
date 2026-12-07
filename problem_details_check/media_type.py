from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional, Tuple

_T = r"[!#$%&'*+.^_`|~0-9A-Za-z-]+"
@dataclass(frozen=True)
class ParsedMediaType:
    essence: str
    parameters: dict

def parse_content_type(raw: str) -> Tuple[Optional[ParsedMediaType], Optional[str]]:
    if not isinstance(raw, str) or not raw or any((ord(c) < 32 and c != '\t') or ord(c) >= 127 for c in raw):
        return None, 'Invalid media type'
    m = re.match(r'\s*(' + _T + r')/(' + _T + r')', raw)
    if not m:
        return None, 'Invalid media type'
    essence = (m.group(1) + '/' + m.group(2)).lower()
    pos, params = m.end(), {}
    while pos < len(raw):
        m = re.match(r'\s*;\s*(' + _T + r')\s*=\s*', raw[pos:])
        if not m:
            if raw[pos:].strip() == '':
                break
            return None, 'Invalid parameter'
        name = m.group(1).lower()
        pos += m.end()
        if name in params or pos >= len(raw):
            return None, 'Invalid parameter'
        if raw[pos] == '"':
            pos += 1
            value = ''
            closed = False
            while pos < len(raw):
                c = raw[pos]
                pos += 1
                if c == '"':
                    closed = True
                    break
                if c == '\\':
                    if pos >= len(raw) or raw[pos] not in '"\\':
                        return None, 'Invalid escape'
                    c = raw[pos]
                    pos += 1
                value += c
            if not closed or not value:
                return None, 'Invalid parameter'
        else:
            m = re.match(_T, raw[pos:])
            if not m:
                return None, 'Invalid parameter'
            value = m.group()
            pos += m.end()
        params[name] = value
    return ParsedMediaType(essence, params), None

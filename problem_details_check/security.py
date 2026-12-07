from __future__ import annotations

import re

_PATTERNS = [
    (r'Traceback \(most recent call last\):|File "[^"\n]+", line \d+', 'Python traceback'),
    (r'(?m)(?:^|\s)at\s+[A-Za-z0-9_.$<>]+\s*\([^()\n]*(?:\.[A-Za-z0-9]{1,8}|[/\\][^()\n]+):\d+(?::\d+)?\)', 'stack frame'),
    (r'(?<![A-Za-z0-9_.:/-])/(?:var|opt|srv|etc|usr|home|root|tmp|Users|Applications|Library)/[A-Za-z0-9._-]+(?:/[A-Za-z0-9._-]+)*', 'filesystem path'),
    (r'(?<![A-Za-z0-9_])[A-Za-z]:\\(?:[A-Za-z0-9._ -]+\\)*[A-Za-z0-9._-]+', 'filesystem path'),
]
def detect_implementation_leak(text: str):
    for pattern, label in _PATTERNS:
        if re.search(pattern, text):
            return label
    return None

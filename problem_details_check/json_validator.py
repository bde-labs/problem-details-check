from __future__ import annotations

import json
import re
from typing import Any, Iterable, List, Optional, Tuple
from .model import Finding, ProblemModel, STANDARD_MEMBERS, HTTP_REASON_PHRASES
from .security import detect_implementation_leak
from .uri import classify_uri_reference

class _Pairs(list):
    pass

def pointer(path, key):
    return path + '/' + str(key).replace('~', '~0').replace('/', '~1')

def load_strict_json(text: str) -> Tuple[Any, List[str]]:
    def reject(value):
        raise ValueError('Invalid JSON constant: ' + value)
    raw = json.loads(text, object_pairs_hook=_Pairs, parse_constant=reject)
    duplicates = []
    def convert(value, path):
        if isinstance(value, _Pairs):
            result = {}
            for key, item in value:
                child = pointer(path, key)
                if key in result:
                    duplicates.append(child)
                result[key] = convert(item, child)
            return result
        if isinstance(value, list):
            return [convert(item, pointer(path, i)) for i, item in enumerate(value)]
        return value
    return convert(raw, ''), duplicates

def add(findings, code, severity, path, message, source='json'):
    findings.append(Finding(code, severity, path, message, source))

def uri_check(value, name, findings, source):
    kind = classify_uri_reference(value)
    path = '/' + name
    if kind == 'empty':
        add(findings, 'empty_uri_reference', 'warning', path, "Member '%s' is an empty URI reference; RFC 3986 resolves it to the base URI, so RFC 9457 recommends an absolute URI or root-relative path." % name, source)
    elif kind == 'invalid':
        add(findings, 'invalid_uri_reference', 'error', path, "Member '%s' is not a valid URI reference." % name, source)
    elif kind == 'non_root_relative':
        add(findings, 'relative_uri_reference', 'warning', path, "Member '%s' uses a non-root or scheme-relative URI reference; RFC 9457 recommends an absolute URI or root-relative path." % name, source)

def leak(value, path, findings, source):
    kind = detect_implementation_leak(value)
    if kind:
        add(findings, 'potential_implementation_leak', 'error', path, 'String contains likely implementation detail (%s); RFC 9457 Section 5 warns against exposing internal debugging data.' % kind, source)

def blank_title(model, findings, source, fallback=None):
    status = model.status if model.status is not None else fallback
    phrases = HTTP_REASON_PHRASES.get(status, ())
    if model.effective_type == 'about:blank' and model.title and model.title.strip() and phrases and model.title not in phrases:
        add(findings, 'about_blank_title_mismatch', 'warning', '/title', 'For "about:blank" with status %s, title %r differs from standard HTTP reason phrase %r (RFC 9457 Section 4.2.1).' % (status, model.title, phrases[0]), source)

def extension_name(name, path, findings, source, top=False):
    if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9._-]*', name):
        add(findings, 'extension_not_xml_name', 'warning', path, 'Extension member name %r is not an XML NCName.' % name, source)
    elif top and not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{2,}', name):
        add(findings, 'non_portable_extension_name', 'warning', path, 'Extension member name %r does not follow RFC 9457 Section 4 portability guidance (start with ASCII letter, ALPHA/DIGIT/_ only, length >= 3).' % name, source)

def validate_json(parsed: Any, dup_paths: Iterable[str] = (), fallback_http_status: Optional[int] = None) -> Tuple[ProblemModel, List[Finding]]:
    model, findings = ProblemModel(), []
    for path in dup_paths:
        add(findings, 'duplicate_json_key', 'error', path, 'Duplicate JSON object key.')
    if not isinstance(parsed, dict):
        add(findings, 'root_not_object', 'error', '', 'Problem document must be an object.')
        return model, findings
    for name, value in parsed.items():
        path = pointer('', name)
        if name in STANDARD_MEMBERS:
            expected = int if name == 'status' else str
            if not isinstance(value, expected) or (name == 'status' and isinstance(value, bool)):
                label = 'a JSON integer' if name == 'status' else 'a JSON string'
                add(findings, 'wrong_member_type', 'error', path, 'Standard member "%s" must be %s, got %s; RFC 9457 Section 3.1 consumers silently ignore wrong-typed standard members.' % (name, label, type(value).__name__))
                continue
            if name == 'status' and not 100 <= value <= 599:
                add(findings, 'invalid_status_range', 'error', path, 'Status must be between 100 and 599.')
                continue
            if name == 'type':
                model.type_value = model.effective_type = value
                uri_check(value, name, findings, 'json')
            else:
                setattr(model, name, value)
                if name == 'instance':
                    uri_check(value, name, findings, 'json')
                if name in ('title', 'detail'):
                    if not value.strip():
                        add(findings, 'empty_' + name, 'warning', path, 'Member %r is empty.' % name)
                    leak(value, path, findings, 'json')
        else:
            model.extensions[name] = value
            extension_name(name, path, findings, 'json', True)
            def scan(item, p):
                if isinstance(item, str):
                    leak(item, p, findings, 'json')
                elif isinstance(item, dict):
                    for key, val in item.items():
                        child = pointer(p, key)
                        extension_name(key, child, findings, 'json')
                        scan(val, child)
                elif isinstance(item, list):
                    for i, val in enumerate(item):
                        scan(val, pointer(p, i))
            scan(value, path)
    blank_title(model, findings, 'json', fallback_http_status)
    return model, findings

from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Any, Iterable
from .model import ENVELOPE_FIELDS, ValidationReport
from .media_type import parse_content_type
from .json_validator import add, load_strict_json, validate_json
from .xml_validator import validate_xml

def validate_envelope(parsed: Any, dup_paths: Iterable[str] = (), strict: bool = False) -> ValidationReport:
    report = ValidationReport(mode='envelope', strict=strict)
    f = report.findings
    for path in dup_paths:
        add(f, 'duplicate_json_key', 'error', path, 'Duplicate JSON object key.')
    if not isinstance(parsed, dict):
        add(f, 'root_not_object', 'error', '', 'Envelope must be an object.')
        return report
    for key in parsed:
        if key not in ENVELOPE_FIELDS:
            add(f, 'unknown_envelope_field', 'error', '/' + key, 'Unknown envelope field.')
    status = parsed.get('http_status')
    if isinstance(status, int) and not isinstance(status, bool) and 100 <= status <= 599:
        report.http_status = status
    else:
        add(f, 'invalid_http_status', 'error', '/http_status', 'HTTP status must be an integer between 100 and 599.')
    report.content_type = parsed.get('content_type')
    media, error = parse_content_type(report.content_type)
    if error or media.essence not in ('application/problem+json', 'application/problem+xml'):
        add(f, 'invalid_content_type', 'error', '/content_type', 'Invalid Problem Details content type.')
        return report
    if media.essence.endswith('+json') and 'charset' in media.parameters and media.parameters['charset'].lower() != 'utf-8':
        add(f, 'non_utf8_charset', 'warning', '/content_type', 'JSON charset is not UTF-8.')
    body = parsed.get('body')
    try:
        if media.essence.endswith('+json'):
            duplicates = []
            if isinstance(body, str):
                body, duplicates = load_strict_json(body)
            if not isinstance(body, dict):
                raise ValueError('Expected JSON object')
            report.problem, found = validate_json(body, duplicates, report.http_status)
        else:
            if not isinstance(body, str):
                raise ValueError('Expected XML string')
            report.problem, found = validate_xml(body, report.http_status)
        f.extend(found)
    except (ValueError, ET.ParseError, RecursionError):
        add(f, 'invalid_envelope_body', 'error', '/body', 'Invalid envelope body.')
        return report
    if report.http_status is not None and report.problem.status is not None and report.http_status != report.problem.status:
        add(f, 'status_mismatch', 'error', '/status', 'HTTP status %s does not match problem status %s (RFC 9457 Section 3.1.2 MUST).' % (report.http_status, report.problem.status))
    return report

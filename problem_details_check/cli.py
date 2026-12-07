from __future__ import annotations

import argparse
import contextlib
import json
import sys
import xml.etree.ElementTree as ET
from typing import List, Optional, TextIO
from .model import STANDARD_MEMBERS, ValidationReport
from .json_validator import load_strict_json, validate_json
from .xml_validator import validate_xml
from .envelope import validate_envelope
from .compare import compare_models
from .media_type import parse_content_type

def main(argv: Optional[List[str]] = None, stdin_bytes: Optional[bytes] = None, stdout: Optional[TextIO] = None, stderr: Optional[TextIO] = None) -> int:
    stdout = stdout if stdout is not None else sys.stdout
    stderr = stderr if stderr is not None else sys.stderr
    parser = argparse.ArgumentParser(prog='problem-details-check')
    parser.add_argument('path')
    parser.add_argument('--format', choices=('auto', 'json', 'xml', 'envelope'), default='auto')
    parser.add_argument('--compare-xml')
    parser.add_argument('--strict', action='store_true')
    parser.add_argument('--json', action='store_true')
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        try:
            args = parser.parse_args(argv)
        except SystemExit as exc:
            return int(exc.code)
        try:
            def read(path):
                if path == '-':
                    data = stdin_bytes if stdin_bytes is not None else sys.stdin.buffer.read()
                else:
                    with open(path, 'rb') as stream:
                        data = stream.read()
                text = data.decode('utf-8-sig')
                if '\x00' in text:
                    raise ValueError('NUL byte in input')
                return text
            text = read(args.path)
            mode = args.format
            parsed, duplicates = None, []
            if mode == 'auto':
                mode = 'xml' if text.lstrip(' \t\r\n').startswith('<') else 'json'
            if mode in ('json', 'envelope'):
                parsed, duplicates = load_strict_json(text)
                if args.format == 'auto' and isinstance(parsed, dict) and 'body' in parsed and ('http_status' in parsed or 'content_type' in parsed) and not STANDARD_MEMBERS.intersection(parsed):
                    mode = 'envelope'
            if args.compare_xml and (mode == 'xml' or (args.path == '-' and args.compare_xml == '-')):
                raise ValueError('Cannot compare XML with this input')
            if mode == 'envelope':
                report = validate_envelope(parsed, duplicates, args.strict)
                media, _ = parse_content_type(report.content_type)
                if args.compare_xml and media and media.essence == 'application/problem+xml':
                    raise ValueError('Cannot compare an XML envelope')
            else:
                report = ValidationReport(mode=mode, strict=args.strict)
                if mode == 'xml':
                    report.problem, report.findings = validate_xml(text)
                else:
                    report.problem, report.findings = validate_json(parsed, duplicates)
            if args.compare_xml:
                other = read(args.compare_xml)
                xml_model, found = validate_xml(other)
                report.findings.extend(found)
                report.findings.extend(compare_models(report.problem, xml_model))
                report.compared_xml = True
            if args.json:
                print(json.dumps(report.to_dict(), ensure_ascii=True))
            else:
                print('%s (%s) errors=%s warnings=%s' % ('PASS' if report.ok else 'FAIL', report.mode, report.error_count, report.warning_count))
                summary = 'summary: type=' + report.problem.effective_type
                if report.problem.status is not None:
                    summary += ' status=' + str(report.problem.status)
                if report.mode == 'envelope' and report.http_status is not None:
                    summary += ' http_status=' + str(report.http_status)
                print(summary)
                for finding in report.findings:
                    print('  [%s] (%s) %s %s: %s' % (finding.severity.upper(), finding.source, finding.code, finding.path, finding.message))
            return 0 if report.ok else 1
        except (OSError, UnicodeError, ValueError, ET.ParseError, RecursionError) as exc:
            print('error: %s' % exc, file=stderr)
            return 2

if __name__ == '__main__':
    sys.exit(main())

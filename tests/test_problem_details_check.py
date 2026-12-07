from __future__ import annotations

import io
import json
import random
import subprocess
import sys
import unittest
from pathlib import Path
from problem_details_check.cli import main
from problem_details_check.uri import classify_uri_reference
from problem_details_check.media_type import parse_content_type

class ValidatorTests(unittest.TestCase):
    def run_cli(self, data, *args):
        out, err = io.StringIO(), io.StringIO()
        code = main(['-', '--json', *args], stdin_bytes=data if isinstance(data, bytes) else data.encode(), stdout=out, stderr=err)
        return code, json.loads(out.getvalue()) if out.getvalue() else None, err.getvalue()

    def sample(self, name, *args):
        return self.run_cli(Path('samples/' + name).read_bytes(), *args)

    def codes(self, data, *args):
        code, report, _ = self.run_cli(data, *args)
        return code, [f['code'] for f in report['findings']]

    def test_valid_json_sample_passes(self):
        code, report, _ = self.sample('valid_problem.json')
        self.assertEqual((code, report['error_count'], report['warning_count']), (0, 0, 0))
        out = io.StringIO()
        self.assertEqual(main(['samples/valid_problem.json'], stdout=out), 0)
        self.assertIn('PASS (json)', out.getvalue())

    def test_valid_xml_sample_passes(self):
        code, report, _ = self.sample('valid_problem.xml')
        self.assertEqual((code, report['error_count'], report['warning_count']), (0, 0, 0))

    def test_valid_envelope_sample_passes(self):
        code, report, _ = self.sample('valid_envelope.json')
        self.assertEqual((code, report['mode'], report['http_status']), (0, 'envelope', 403))

    def test_broken_json_sample_fails(self):
        code, report, _ = self.sample('broken_problem.json')
        self.assertEqual(code, 1)
        self.assertEqual({f['code'] for f in report['findings']}, {'relative_uri_reference', 'wrong_member_type', 'potential_implementation_leak', 'non_portable_extension_name'})

    def test_broken_xml_sample_fails(self):
        code, report, _ = self.sample('broken_problem.xml')
        self.assertEqual(code, 1)
        self.assertEqual({f['code'] for f in report['findings']}, {'duplicate_standard_element', 'xml_foreign_namespace'})

    def test_xml_mixed_i_and_other_children_is_valid_object(self):
        xml = '<problem xmlns="urn:ietf:rfc:7807"><values><i>a</i><other>b</other></values></problem>'
        code, report, _ = self.run_cli(xml)
        self.assertEqual((code, report['findings']), (0, []))
        from problem_details_check.compare import compare_models
        from problem_details_check.json_validator import validate_json
        from problem_details_check.xml_validator import validate_xml
        json_model, j_findings = validate_json({'values': {'i': 'a', 'other': 'b'}}, [])
        xml_model, x_findings = validate_xml(xml)
        self.assertEqual(xml_model.extensions, {'values': {'i': 'a', 'other': 'b'}})
        self.assertEqual((j_findings, x_findings, compare_models(json_model, xml_model)), ([], [], []))
        arr_model, arr_findings = validate_xml('<problem xmlns="urn:ietf:rfc:7807"><values><i>a</i><i>b</i></values></problem>')
        self.assertEqual((arr_findings, arr_model.extensions), ([], {'values': ['a', 'b']}))
        dup_code, dup_codes = self.codes('<problem xmlns="urn:ietf:rfc:7807"><values><i>a</i><i>b</i><other>c</other></values></problem>')
        self.assertEqual((dup_code, dup_codes), (1, ['xml_duplicate_object_member']))

    def test_broken_envelope_sample_fails(self):
        code, report, _ = self.sample('broken_envelope.json')
        self.assertEqual(code, 1)
        self.assertEqual({f['code'] for f in report['findings']}, {'about_blank_title_mismatch', 'status_mismatch'})

    def test_compare_xml_valid_match(self):
        code, report, _ = self.sample('valid_problem.json', '--compare-xml', 'samples/valid_problem.xml')
        self.assertEqual(code, 0)
        self.assertTrue(report['compared_xml'])

    def test_compare_xml_detects_standard_and_extension_mismatches(self):
        from problem_details_check.compare import compare_models
        from problem_details_check.model import ProblemModel
        a = ProblemModel(status=400, title='A', extensions={'values': [1, 2], 'one': 1})
        b = ProblemModel(status=500, title='B', extensions={'values': ['3'], 'two': '2'})
        findings = compare_models(a, b)
        self.assertEqual({f.path for f in findings}, {'/status', '/title', '/values/0', '/values/1', '/one', '/two'})
        self.assertTrue(all(f.source == 'compare' and f.code == 'json_xml_mismatch' for f in findings))

    def test_compare_xml_from_json_envelope_uses_body_status(self):
        data = Path('samples/valid_envelope.json').read_text().replace('"http_status":403', '"http_status":502')
        code, report, _ = self.run_cli(data, '--compare-xml', 'samples/valid_problem.xml')
        self.assertEqual(code, 1)
        self.assertEqual([f['code'] for f in report['findings']], ['status_mismatch'])
        self.assertEqual(report['findings'][0]['source'], 'json')
        data = json.dumps({'http_status': 403, 'content_type': 'application/problem+json', 'body': {'status': 400, 'title': ' ', 'balance': 30}})
        code, report, _ = self.run_cli(data, '--compare-xml', 'samples/broken_problem.xml')
        self.assertEqual(code, 1)
        self.assertEqual({f['source'] for f in report['findings']}, {'json', 'xml', 'compare'})

    def test_json_root_not_object_and_duplicate_keys(self):
        for data in ('[]', 'null', '3'):
            self.assertIn('root_not_object', self.codes(data)[1])
        self.assertEqual(self.codes('{"a":1,"a":2,"nested":{"b":1,"b":2}}')[1].count('duplicate_json_key'), 2)
        for data in ('NaN', 'Infinity', '-Infinity'):
            self.assertEqual(self.run_cli(data)[0], 2)

    def test_json_wrong_member_types_all_standard_fields(self):
        for field, value in [('type', 1), ('status', '403'), ('status', True), ('status', 403.0), ('title', 1), ('detail', {}), ('instance', [])]:
            _, report, _ = self.run_cli(json.dumps({field: value}))
            self.assertIn('wrong_member_type', [f['code'] for f in report['findings']])
            self.assertEqual(report['problem']['effective_type'], 'about:blank')

    def test_json_status_range_and_empty_title_detail(self):
        for status in (99, 600):
            self.assertIn('invalid_status_range', self.codes(json.dumps({'status': status}))[1])
        self.assertEqual(set(self.codes('{"title":" ","detail":""}')[1]), {'empty_title', 'empty_detail'})

    def test_uri_reference_allowlist_and_classification(self):
        for value in ('https://example.com/a', 'tag:abc', 'urn:abc', 'about:blank', 'https://user@localhost/err#frag', 'http://[::1]:8080/err', 'http://[2001:db8::1]/err', 'http://[::ffff:192.0.2.128]/err', 'http://[v1.fe80::a+en1]/err'):
            self.assertEqual(classify_uri_reference(value), 'absolute')
        self.assertEqual(classify_uri_reference('/probs/err'), 'root_relative')
        for value in ('err', './err', '//example.com/err'):
            self.assertEqual(classify_uri_reference(value), 'non_root_relative')
        self.assertEqual(classify_uri_reference(''), 'empty')
        code, report, _ = self.run_cli('{"type":""}')
        self.assertEqual(code, 0)
        self.assertEqual(report['problem']['effective_type'], '')
        self.assertEqual([(f['code'], f['severity']) for f in report['findings']], [('empty_uri_reference', 'warning')])
        self.assertEqual(self.run_cli('{"type":""}', '--strict')[0], 1)
        code, report, _ = self.run_cli('<problem xmlns="urn:ietf:rfc:7807"><instance></instance></problem>')
        self.assertEqual(code, 0)
        self.assertEqual([(f['code'], f['severity']) for f in report['findings']], [('empty_uri_reference', 'warning')])
        for value in ('err', './err', '//example.com/err'):
            self.assertIn('relative_uri_reference', self.codes(json.dumps({'type': value}))[1])
        for value in ('a b', '%2G', 'a#b#c', '123:a', 'http://host:abc', '[', 'http://[:::]/', 'http://[dead]/', 'http://[1:2:3:4:5:6:7:8:9]/', 'http://[::1/', 'http://[]/'):
            self.assertEqual(classify_uri_reference(value), 'invalid')
            self.assertIn('invalid_uri_reference', self.codes(json.dumps({'type': value}))[1])

    def test_about_blank_reason_phrases_and_envelope_fallback(self):
        for status, title in ((413, 'Content Too Large'), (413, 'Payload Too Large'), (422, 'Unprocessable Content'), (422, 'Unprocessable Entity'), (429, 'Too Many Requests'), (451, 'Unavailable For Legal Reasons'), (507, 'Insufficient Storage')):
            self.assertEqual(self.run_cli(json.dumps({'status': status, 'title': title}))[0], 0)
        self.assertEqual(self.run_cli('{"type":"about:blank","status":403,"title":"Forbidden"}')[0], 0)
        self.assertIn('about_blank_title_mismatch', self.codes('{"status":403,"title":"Not Found"}')[1])
        self.assertIn('about_blank_title_mismatch', self.codes('{"status":429,"title":"Not Found"}')[1])
        self.assertIn('about_blank_title_mismatch', self.codes('{"status":451,"title":"Forbidden"}')[1])
        self.assertIn('about_blank_title_mismatch', self.codes('{"status":507,"title":"Internal Server Error"}')[1])
        self.assertIn('about_blank_title_mismatch', self.codes('{"http_status":403,"content_type":"application/problem+json","body":{"title":"Not Found"}}')[1])

    def test_extension_naming_xml_ncname_and_portability(self):
        _, codes = self.codes('{"1bad":1,"ns:key":1,"bad key":1,"id":1,"_ext":1,"x-err":1,"nested":{"bad key":1}}')
        self.assertEqual(codes.count('extension_not_xml_name'), 4)
        self.assertEqual(codes.count('non_portable_extension_name'), 3)
        _, report, _ = self.run_cli('<problem xmlns="urn:ietf:rfc:7807"><é>value</é></problem>')
        self.assertEqual([(f['code'], f['path']) for f in report['findings']], [('non_portable_extension_name', '/é')])

    def test_security_leak_detection_and_no_false_positives(self):
        from problem_details_check.security import detect_implementation_leak
        for value in ('Traceback (most recent call last):', 'at run (/srv/a.js:42)', '/var/app/x.py', '/opt/svc/a', 'C:\\srv\\app\\h.cs'):
            self.assertIsNotNone(detect_implementation_leak(value))
        data = json.dumps({'title': '/var/app/x.py', 'detail': 'Traceback (most recent call last):', 'nested': {'value': 'C:\\srv\\app\\h.cs'}})
        _, report, _ = self.run_cli(data)
        self.assertEqual({f['path'] for f in report['findings'] if f['code'] == 'potential_implementation_leak'}, {'/title', '/detail', '/nested/value'})
        self.assertIsNotNone(detect_implementation_leak('at com.example.Service.run(Service.java:42)'))
        for value in ('Payment failed at checkout (code:403)', 'https://example.com/var/status', '/accounts/12345'):
            self.assertIsNone(detect_implementation_leak(value))

    def test_xml_dtd_and_entity_blocked_before_parse(self):
        for value in ('<!DOCTYPE problem>', '<!ENTITY x "y">'):
            self.assertIn('xml_unsafe_dtd', self.codes(value, '--format', 'xml')[1])

    def test_xml_root_namespace_and_9457_trap(self):
        for value in ('<problem/>', '<error/>', '<problem xmlns="urn:ietf:rfc:9457"/>'):
            self.assertIn('invalid_xml_root', self.codes(value)[1])

    def test_xml_standard_element_parity_and_status_edge_cases(self):
        for value in ('0403', '0' * 5000 + '403', '+403', '+0403'):
            code, report, _ = self.run_cli('<problem xmlns="urn:ietf:rfc:7807"><status>' + value + '</status></problem>')
            self.assertEqual((code, report['problem']['status'], report['findings']), (0, 403, []))
        for value in ('-403', '+', 'abc', '<x/>'):
            self.assertIn('invalid_xml_standard_element', self.codes('<problem xmlns="urn:ietf:rfc:7807"><status>' + value + '</status></problem>')[1])
        for value in ('99', '+99', '600', '+600', '9' * 5000, '0' * 5000, '0' * 5000 + '600'):
            code, codes = self.codes('<problem xmlns="urn:ietf:rfc:7807"><status>' + value + '</status></problem>')
            self.assertEqual(code, 1)
            self.assertIn('invalid_status_range', codes)
        _, codes = self.codes('<problem xmlns="urn:ietf:rfc:7807"><type>err</type><instance>%2G</instance><title> </title><detail>/var/app/x.py</detail></problem>')
        self.assertEqual(set(codes), {'relative_uri_reference', 'invalid_uri_reference', 'empty_title', 'potential_implementation_leak'})
        _, report, _ = self.run_cli('<problem xmlns="urn:ietf:rfc:7807"><status>403</status><title>Not Found</title><detail> </detail></problem>')
        self.assertEqual(report['problem']['effective_type'], 'about:blank')
        self.assertEqual({f['code'] for f in report['findings']}, {'empty_detail', 'about_blank_title_mismatch'})

    def test_xml_mixed_content_and_duplicate_extensions(self):
        _, codes = self.codes('<problem xmlns="urn:ietf:rfc:7807">text<id><foo>1</foo>tail<foo>2</foo></id><id>3</id></problem>')
        self.assertEqual(codes.count('xml_mixed_content'), 2)
        self.assertEqual(codes.count('xml_duplicate_object_member'), 2)
        self.assertIn('non_portable_extension_name', codes)

    def test_envelope_media_type_parameters_and_charset(self):
        for content in (
            'application/problem+json; charset="UTF-8"',
            'application/problem+json; charset=utf-8',
            'application/problem+json;\tcharset=utf-8',
            '\tapplication/problem+json\t;\tcharset="UTF-8"\t',
        ):
            self.assertEqual(self.run_cli(json.dumps({'http_status': 200, 'content_type': content, 'body': {}}))[0], 0)
        for content in (
            'application/json',
            'application/problem+json;',
            'application/problem+json; x=a; X=b',
            'application/problem+json; x="a',
            'application/problem+json;\rcharset=utf-8',
            'application/problem+json;\ncharset=utf-8',
            'application/problem+json;\x0bcharset=utf-8',
            'application/problem+json;\x7fcharset=utf-8',
        ):
            _, codes = self.codes(json.dumps({'http_status': 200, 'content_type': content, 'body': None}))
            self.assertIn('invalid_content_type', codes)
            self.assertNotIn('invalid_envelope_body', codes)
        self.assertIn('non_utf8_charset', self.codes('{"http_status":200,"content_type":"application/problem+json; charset=latin1","body":{}}')[1])

    def test_envelope_xml_body_and_string_json_body(self):
        for content, body in [('application/problem+xml', '<problem xmlns="urn:ietf:rfc:7807"/>'), ('application/problem+json', '{}')]:
            self.assertEqual(self.run_cli(json.dumps({'http_status': 200, 'content_type': content, 'body': body}))[0], 0)
        for content, body in [('application/problem+json', '{'), ('application/problem+json', []), ('application/problem+xml', {}), ('application/problem+xml', '<problem>')]:
            self.assertIn('invalid_envelope_body', self.codes(json.dumps({'http_status': 200, 'content_type': content, 'body': body}))[1])
        for content, body in [('application/problem+json', '{"status":403}'), ('application/problem+xml', '<problem xmlns="urn:ietf:rfc:7807"><status>403</status></problem>')]:
            self.assertIn('status_mismatch', self.codes(json.dumps({'http_status': 502, 'content_type': content, 'body': body}))[1])

    def test_envelope_unknown_and_missing_fields_and_duplicate_keys(self):
        _, codes = self.codes('{"http_status":true,"content_type":"application/problem+json","extra":1}', '--format', 'envelope')
        self.assertTrue({'unknown_envelope_field', 'invalid_http_status', 'invalid_envelope_body'} <= set(codes))
        for status in (True, '200', 99, 600, None):
            envelope = {'content_type': 'application/problem+json', 'body': {}}
            if status is not None:
                envelope['http_status'] = status
            self.assertIn('invalid_http_status', self.codes(json.dumps(envelope), '--format', 'envelope')[1])
        self.assertIn('invalid_content_type', self.codes('{"http_status":200,"body":{}}', '--format', 'envelope')[1])
        for data in ('{"http_status":200,"http_status":201,"content_type":"application/problem+json","body":{}}', '{"http_status":200,"content_type":"application/problem+json","body":{"x":1,"x":2}}'):
            self.assertIn('duplicate_json_key', self.codes(data)[1])

    def test_auto_detection_does_not_misclassify_problem_with_body_extension(self):
        data = '{"type":"about:blank","body":{},"http_status":200}'
        self.assertEqual(self.run_cli(data)[1]['mode'], 'json')
        self.assertEqual(self.run_cli(data, '--format', 'envelope')[1]['mode'], 'envelope')

    def test_strict_mode_promotes_warnings_to_exit_1(self):
        self.assertEqual(self.run_cli('{"type":"err"}')[0], 0)
        code, report, _ = self.run_cli('{"type":"err"}', '--strict')
        self.assertEqual(code, 1)
        self.assertFalse(report['ok'])

    def test_stdin_and_utf8_bom_handling(self):
        for name in ('valid_problem.json', 'valid_problem.xml', 'valid_envelope.json'):
            self.assertEqual(self.run_cli(b'\xef\xbb\xbf' + Path('samples/' + name).read_bytes())[0], 0)

    def test_cli_usage_missing_and_invalid_options(self):
        for args in ([], ['--nope'], ['x', '--format', 'yaml']):
            out, err = io.StringIO(), io.StringIO()
            self.assertEqual(main(args, stdout=out, stderr=err), 2)
            self.assertEqual(out.getvalue(), '')
            self.assertTrue(err.getvalue())

    def test_cli_compare_xml_usage_errors(self):
        xml_envelope = json.dumps({'http_status': 200, 'content_type': 'application/problem+xml', 'body': '<problem xmlns="urn:ietf:rfc:7807"/>'})
        for data, args in [('<problem/>', ('--format', 'xml', '--compare-xml', 'samples/valid_problem.xml')), ('<problem/>', ('--compare-xml', 'samples/valid_problem.xml')), (xml_envelope, ('--compare-xml', 'samples/valid_problem.xml')), ('{}', ('--compare-xml', '-')), ('{}', ('--compare-xml', 'missing')), ('{}', ('--compare-xml', 'samples/valid_problem.json'))]:
            code, report, err = self.run_cli(data, *args)
            self.assertEqual(code, 2)
            self.assertIsNone(report)
            self.assertTrue(err)

    def test_cli_bad_file_utf8_nul_and_syntax_errors(self):
        for data in (b'\xff', b'\x00', b'{', b'<problem>'):
            code, report, err = self.run_cli(data)
            self.assertEqual(code, 2)
            self.assertIsNone(report)
            self.assertTrue(err)
        for path in ('missing', 'samples'):
            out, err = io.StringIO(), io.StringIO()
            self.assertEqual(main([path, '--json'], stdout=out, stderr=err), 2)
            self.assertEqual(out.getvalue(), '')
            self.assertTrue(err.getvalue())

    def test_module_entry_points_both_work(self):
        for module in ('problem_details_check', 'problem_details_check.cli'):
            result = subprocess.run([sys.executable, '-B', '-m', module, 'samples/valid_problem.json'], capture_output=True)
            self.assertEqual(result.returncode, 0)

    def test_json_output_is_pure_ascii_and_schema_complete(self):
        out = io.StringIO()
        self.assertEqual(main(['samples/broken_problem.json', '--json'], stdout=out), 1)
        self.assertTrue(out.getvalue().isascii())
        report = json.loads(out.getvalue())
        self.assertTrue({'ok', 'mode', 'strict', 'compared_xml', 'error_count', 'warning_count', 'problem', 'findings'} <= report.keys())
        self.assertEqual(set(report['findings'][0]), {'code', 'severity', 'path', 'message', 'source'})

    def test_deterministic_short_fuzz_no_unhandled_exceptions(self):
        rng = random.Random(42)
        for _ in range(200):
            value = ''.join(chr(rng.randrange(32, 128)) for _ in range(rng.randrange(30)))
            classify_uri_reference(value)
            parse_content_type(value)
            code, report, err = self.run_cli(value)
            self.assertIn(code, (0, 1, 2))
            self.assertEqual(report is None, code == 2)
            if code == 2:
                self.assertTrue(err)
            else:
                self.assertFalse(err)
                self.assertEqual(report['ok'], code == 0)

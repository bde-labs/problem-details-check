# problem-details-check

Problem Details documents can hide interoperability errors and expose implementation details.

[![Checks](https://github.com/bde-labs/problem-details-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/problem-details-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen) ![MIT](https://img.shields.io/badge/license-MIT-blue)

## Quickstart

```sh
uvx --from git+https://github.com/bde-labs/problem-details-check problem-details-check samples/valid_problem.json
pipx install git+https://github.com/bde-labs/problem-details-check
python3 -B -m problem_details_check samples/valid_problem.json
```

From a checkout, try the bundled samples:

```text
$ python3 -B -m problem_details_check.cli samples/valid_problem.json
PASS (json) errors=0 warnings=0
summary: type=https://example.com/probs/out-of-credit status=403

$ python3 -B -m problem_details_check.cli samples/valid_problem.json --compare-xml samples/valid_problem.xml
PASS (json) errors=0 warnings=0
summary: type=https://example.com/probs/out-of-credit status=403

$ python3 -B -m problem_details_check.cli samples/broken_problem.json
FAIL (json) errors=2 warnings=2
summary: type=out-of-credit
  [WARNING] (json) relative_uri_reference /type: Member 'type' uses a non-root or scheme-relative URI reference; RFC 9457 recommends an absolute URI or root-relative path.
  [ERROR] (json) wrong_member_type /status: Standard member "status" must be a JSON integer, got str; RFC 9457 Section 3.1 consumers silently ignore wrong-typed standard members.
  [ERROR] (json) potential_implementation_leak /detail: String contains likely implementation detail (Python traceback); RFC 9457 Section 5 warns against exposing internal debugging data.
  [WARNING] (json) non_portable_extension_name /x-err: Extension member name 'x-err' does not follow RFC 9457 Section 4 portability guidance (start with ASCII letter, ALPHA/DIGIT/_ only, length >= 3).

$ python3 -B -m problem_details_check.cli samples/broken_problem.xml
FAIL (xml) errors=2 warnings=0
summary: type=https://example.com/probs/out-of-credit status=403
  [ERROR] (xml) duplicate_standard_element /title: Standard XML element <title> may appear at most once (RFC 9457 Appendix B).
  [ERROR] (xml) xml_foreign_namespace /trace_id: Element <trace_id> uses namespace 'https://example.net/ns'; RFC 9457 Appendix B requires all elements to use 'urn:ietf:rfc:7807'.

$ python3 -B -m problem_details_check.cli samples/broken_envelope.json
FAIL (envelope) errors=1 warnings=1
summary: type=about:blank status=403 http_status=502
  [WARNING] (json) about_blank_title_mismatch /title: For "about:blank" with status 403, title 'Not Found' differs from standard HTTP reason phrase 'Forbidden' (RFC 9457 Section 4.2.1).
  [ERROR] (json) status_mismatch /status: HTTP status 502 does not match problem status 403 (RFC 9457 Section 3.1.2 MUST).
```

## What it checks

It checks JSON and XML Problem Details, saved HTTP envelopes, URI references, extension portability, common implementation leaks, and semantic JSON/XML equivalence. Use `--format` to select an input format, `--json` for structured output, `--strict` to fail on warnings, and `-` to read stdin. Exit codes are 0 for pass, 1 for validation failure, and 2 for usage or input errors.

## Scope and non-goals

The tool works offline and does not dereference URIs or contact HTTP servers. Leak detection is heuristic and cannot guarantee that a document contains no sensitive information. It does not validate application-specific extension schemas.

## Contributing

Issues, synthetic fixtures, and pull requests are welcome. Run `bash check` before submitting changes.

Report bugs or request checks at https://github.com/bde-labs/problem-details-check/issues. Ask questions and share fixtures at https://github.com/bde-labs/problem-details-check/discussions.

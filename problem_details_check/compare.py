from __future__ import annotations

from typing import Any, List

from .model import Finding, ProblemModel
from .json_validator import add, pointer

def normalize(value: Any) -> Any:
    if value is None:
        return ''
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        return [normalize(v) for v in value]
    if isinstance(value, dict):
        return {k: normalize(v) for k, v in value.items()}
    return value

def compare_models(json_model: ProblemModel, xml_model: ProblemModel) -> List[Finding]:
    findings = []
    def compare(a, b, path):
        if isinstance(a, dict) and isinstance(b, dict):
            for key in sorted(set(a) | set(b)):
                p = pointer(path, key)
                if key not in a or key not in b:
                    add(findings, 'json_xml_mismatch', 'error', p, 'JSON and XML values differ.', 'compare')
                else:
                    compare(a[key], b[key], p)
        elif isinstance(a, list) and isinstance(b, list):
            for i in range(max(len(a), len(b))):
                p = pointer(path, i)
                if i >= len(a) or i >= len(b):
                    add(findings, 'json_xml_mismatch', 'error', p, 'JSON and XML values differ.', 'compare')
                else:
                    compare(a[i], b[i], p)
        elif a != b:
            add(findings, 'json_xml_mismatch', 'error', path, 'JSON and XML values differ.', 'compare')
    for name in ('effective_type', 'status', 'title', 'detail', 'instance'):
        compare(getattr(json_model, name), getattr(xml_model, name), '/' + ('type' if name == 'effective_type' else name))
    compare(normalize(json_model.extensions), xml_model.extensions, '')
    return findings

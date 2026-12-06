from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from typing import List, Optional, Tuple
from .model import RFC7807_NS, STANDARD_MEMBERS, Finding, ProblemModel
from .json_validator import add, pointer, uri_check, leak, blank_title

UNSAFE = re.compile(r'<!\s*(?:DOCTYPE|ENTITY)\b', re.I)
def validate_xml(text: str, fallback_http_status: Optional[int] = None) -> Tuple[ProblemModel, List[Finding]]:
    model, findings = ProblemModel(), []
    if UNSAFE.search(text):
        add(findings, 'xml_unsafe_dtd', 'error', '', 'DTD and entity declarations are not allowed.', 'xml')
        return model, findings
    root = ET.fromstring(text)
    if root.tag != '{%s}problem' % RFC7807_NS:
        add(findings, 'invalid_xml_root', 'error', '', 'Root must be a problem element in the RFC 7807 namespace.', 'xml')
        return model, findings
    def local(elem):
        return elem.tag.split('}', 1)[-1]
    def inspect(elem, path):
        if len(elem) and ((elem.text and elem.text.strip()) or any(c.tail and c.tail.strip() for c in elem)):
            add(findings, 'xml_mixed_content', 'error', path, 'Container contains mixed text and elements.', 'xml')
        for child in elem:
            cp = pointer(path, local(child))
            if not child.tag.startswith('{%s}' % RFC7807_NS):
                ns = child.tag[1:].split('}', 1)[0] if child.tag.startswith('{') else ''
                add(findings, 'xml_foreign_namespace', 'error', cp, "Element <%s> uses namespace %r; RFC 9457 Appendix B requires all elements to use 'urn:ietf:rfc:7807'." % (local(child), ns), 'xml')
            inspect(child, cp)
    inspect(root, '')
    def extension(elem, path):
        children = list(elem)
        if not children:
            value = elem.text or ''
            leak(value, path, findings, 'xml')
            return value
        names = [local(c) for c in children]
        if 'i' in names:
            if any(n != 'i' for n in names):
                add(findings, 'xml_mixed_array_children', 'error', path, 'Extension element mixes <i> array items with non-<i> sibling elements (RFC 9457 Appendix B).', 'xml')
            return [extension(c, pointer(path, i)) for i, c in enumerate(children)]
        result = {}
        for child in children:
            name = local(child)
            cp = pointer(path, name)
            if name in result:
                add(findings, 'xml_duplicate_object_member', 'error', cp, 'Duplicate XML object member.', 'xml')
            result[name] = extension(child, cp)
        return result
    seen = set()
    for child in root:
        name = local(child)
        path = pointer('', name)
        if name in STANDARD_MEMBERS and child.tag.startswith('{%s}' % RFC7807_NS):
            if name in seen:
                add(findings, 'duplicate_standard_element', 'error', path, 'Standard XML element <%s> may appear at most once (RFC 9457 Appendix B).' % name, 'xml')
                continue
            seen.add(name)
            if len(child):
                add(findings, 'invalid_xml_standard_element', 'error', path, 'Standard XML element must not contain child elements.', 'xml')
                continue
            value = child.text or ''
            if name == 'status':
                value = value.strip()
                if re.fullmatch(r'\+?[0-9]+', value):
                    digits = value.lstrip('+').lstrip('0')
                    if len(digits) == 3 and '100' <= digits <= '599':
                        model.status = int(digits)
                    else:
                        add(findings, 'invalid_status_range', 'error', path, 'Status must be between 100 and 599.', 'xml')
                else:
                    add(findings, 'invalid_xml_standard_element', 'error', path, 'Invalid XML status.', 'xml')
            elif name == 'type':
                model.type_value = model.effective_type = value
                uri_check(value, name, findings, 'xml')
            else:
                setattr(model, name, value)
                if name == 'instance':
                    uri_check(value, name, findings, 'xml')
                if name in ('title', 'detail'):
                    if not value.strip():
                        add(findings, 'empty_' + name, 'warning', path, 'Member %r is empty.' % name, 'xml')
                    leak(value, path, findings, 'xml')
        else:
            if name in model.extensions:
                add(findings, 'xml_duplicate_object_member', 'error', path, 'Duplicate XML object member.', 'xml')
            if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{2,}', name):
                add(findings, 'non_portable_extension_name', 'warning', path, 'Extension member name %r does not follow RFC 9457 Section 4 portability guidance (start with ASCII letter, ALPHA/DIGIT/_ only, length >= 3).' % name, 'xml')
            model.extensions[name] = extension(child, path)
    blank_title(model, findings, 'xml', fallback_http_status)
    order = {}
    for index, child in enumerate(root):
        order.setdefault(pointer('', local(child)), index)
    findings.sort(key=lambda finding: order.get('/' + finding.path.split('/')[1], len(order)) if finding.path.startswith('/') else -1)
    return model, findings

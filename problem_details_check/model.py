from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional, Tuple

RFC7807_NS = 'urn:ietf:rfc:7807'
STANDARD_MEMBERS = frozenset({'type', 'status', 'title', 'detail', 'instance'})
ENVELOPE_FIELDS = frozenset({'http_status', 'content_type', 'body'})
HTTP_REASON_PHRASES: Dict[int, Tuple[str, ...]] = {
    100: ('Continue',),
    101: ('Switching Protocols',),
    102: ('Processing',),
    103: ('Early Hints',),
    200: ('OK',),
    201: ('Created',),
    202: ('Accepted',),
    203: ('Non-Authoritative Information',),
    204: ('No Content',),
    205: ('Reset Content',),
    206: ('Partial Content',),
    207: ('Multi-Status',),
    208: ('Already Reported',),
    226: ('IM Used',),
    300: ('Multiple Choices',),
    301: ('Moved Permanently',),
    302: ('Found',),
    303: ('See Other',),
    304: ('Not Modified',),
    305: ('Use Proxy',),
    307: ('Temporary Redirect',),
    308: ('Permanent Redirect',),
    400: ('Bad Request',),
    401: ('Unauthorized',),
    402: ('Payment Required',),
    403: ('Forbidden',),
    404: ('Not Found',),
    405: ('Method Not Allowed',),
    406: ('Not Acceptable',),
    407: ('Proxy Authentication Required',),
    408: ('Request Timeout',),
    409: ('Conflict',),
    410: ('Gone',),
    411: ('Length Required',),
    412: ('Precondition Failed',),
    413: ('Content Too Large', 'Payload Too Large', 'Request Entity Too Large'),
    414: ('URI Too Long', 'Request-URI Too Long'),
    415: ('Unsupported Media Type',),
    416: ('Range Not Satisfiable', 'Requested Range Not Satisfiable'),
    417: ('Expectation Failed',),
    421: ('Misdirected Request',),
    422: ('Unprocessable Content', 'Unprocessable Entity'),
    423: ('Locked',),
    424: ('Failed Dependency',),
    425: ('Too Early',),
    426: ('Upgrade Required',),
    428: ('Precondition Required',),
    429: ('Too Many Requests',),
    431: ('Request Header Fields Too Large',),
    451: ('Unavailable For Legal Reasons',),
    500: ('Internal Server Error',),
    501: ('Not Implemented',),
    502: ('Bad Gateway',),
    503: ('Service Unavailable',),
    504: ('Gateway Timeout',),
    505: ('HTTP Version Not Supported',),
    506: ('Variant Also Negotiates',),
    507: ('Insufficient Storage',),
    508: ('Loop Detected',),
    510: ('Not Extended',),
    511: ('Network Authentication Required',),
}

@dataclass(frozen=True)
class Finding:
    code: str
    severity: str
    path: str
    message: str
    source: str = 'json'

@dataclass
class ProblemModel:
    effective_type: str = 'about:blank'
    type_value: Optional[str] = None
    status: Optional[int] = None
    title: Optional[str] = None
    detail: Optional[str] = None
    instance: Optional[str] = None
    extensions: Dict[str, Any] = field(default_factory=dict)

@dataclass
class ValidationReport:
    mode: str = 'json'
    strict: bool = False
    compared_xml: bool = False
    problem: ProblemModel = field(default_factory=ProblemModel)
    findings: List[Finding] = field(default_factory=list)
    http_status: Optional[int] = None
    content_type: Optional[str] = None

    @property
    def error_count(self) -> int:
        return sum(f.severity == 'error' for f in self.findings)

    @property
    def warning_count(self) -> int:
        return sum(f.severity == 'warning' for f in self.findings)

    @property
    def ok(self) -> bool:
        return not self.error_count and (not self.strict or not self.warning_count)

    def to_dict(self) -> Dict[str, Any]:
        p = self.problem
        result = dict(ok=self.ok, mode=self.mode, strict=self.strict, compared_xml=self.compared_xml, error_count=self.error_count, warning_count=self.warning_count, problem=dict(effective_type=p.effective_type, status=p.status, title=p.title, instance=p.instance, extension_names=sorted(p.extensions)), findings=[asdict(f) for f in self.findings])
        if self.mode == 'envelope':
            result.update(http_status=self.http_status, content_type=self.content_type)
        return result

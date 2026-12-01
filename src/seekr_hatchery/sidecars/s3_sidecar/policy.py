"""Path-policy classification for proxied S3 data-plane requests."""

import http.client
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import parse_qs, unquote, urlsplit

from seekr_hatchery.sidecars.s3_sidecar.config import S3Permission, S3Rule


@dataclass(frozen=True)
class PolicyTarget:
    """One permission check derived from an S3 HTTP request."""

    permission: S3Permission
    bucket: str
    key: str


def _bucket_and_key(path: str) -> tuple[str, str] | None:
    parts = path.lstrip("/").split("/", 1)
    if not parts[0]:
        return None
    bucket = unquote(parts[0])
    key = unquote(parts[1]) if len(parts) == 2 else ""
    return bucket, key


def _copy_source(value: str) -> tuple[str, str] | None:
    source = urlsplit(value.lstrip("/"))
    return _bucket_and_key(source.path)


class _DeleteValidator:
    """Bounded XML event state; never constructs a document tree."""

    def __init__(self, accept_key: Callable[[str], bool]) -> None:
        self._accept_key = accept_key
        self.events = 0
        self._stack: list[str] = []
        self._namespace = ""
        self._objects = 0
        self._quiet_seen = False
        self._fields: set[str] = set()
        self._text = ""
        self._text_bytes = 0

    def start(self, tag: str, attributes: dict[str, str]) -> None:
        self.events += 1
        if attributes:
            raise ValueError("attributes are not supported")
        depth = len(self._stack)
        if depth == 0:
            self._namespace = "{http://s3.amazonaws.com/doc/2006-03-01/}" if tag.startswith("{") else ""
            allowed = {"Delete"}
        elif depth == 1:
            allowed = {"Object", "Quiet"}
        elif depth == 2 and self._stack[-1] == "Object":
            allowed = {"Key", "VersionId"} - self._fields
        else:
            raise ValueError("unexpected nesting")
        name = tag.removeprefix(self._namespace)
        if name not in allowed or tag != f"{self._namespace}{name}":
            raise ValueError("unexpected element")
        if name == "Object":
            self._objects += 1
            if self._objects > 1000:
                raise ValueError("too many objects")
            self._fields = set()
        elif name == "Quiet":
            if self._quiet_seen:
                raise ValueError("duplicate Quiet")
            self._quiet_seen = True
        elif name in {"Key", "VersionId"}:
            self._fields.add(name)
        self._text = ""
        self._text_bytes = 0
        self._stack.append(name)

    def data(self, text: str) -> None:
        self.events += 1
        name = self._stack[-1] if self._stack else ""
        if name not in {"Key", "VersionId", "Quiet"}:
            if text.strip():
                raise ValueError("unexpected text")
            return
        self._text_bytes += len(text.encode("utf-8"))
        limit = 5 if name == "Quiet" else 1024
        if self._text_bytes > limit:
            raise ValueError("field text exceeds limit")
        self._text += text

    def end(self, tag: str) -> None:
        self.events += 1
        name = self._stack.pop()
        if name == "Key" and (not self._text or not self._accept_key(self._text)):
            raise ValueError("empty or denied key")
        if name == "Object" and "Key" not in self._fields:
            raise ValueError("missing key")
        if name == "Quiet" and self._text not in {"true", "false"}:
            raise ValueError("invalid Quiet")
        self._text = ""
        self._text_bytes = 0

    def doctype(self, name: str, pubid: str | None, system: str | None) -> None:
        raise ValueError("DTD declarations are not allowed")

    def close(self) -> None:
        if not self._objects:
            raise ValueError("empty batch")


def _process_delete(body: bytes, accept_key: Callable[[str], bool]) -> bool:
    validator = _DeleteValidator(accept_key)
    parser = ET.XMLParser(target=validator)
    stalled_bytes = 0
    try:
        for offset in range(0, len(body), 16 * 1024):
            chunk = body[offset : offset + 16 * 1024]
            events = validator.events
            parser.feed(chunk)
            stalled_bytes = stalled_bytes + len(chunk) if events == validator.events else 0
            # Expat may buffer unfinished tags/attributes/comments before emitting an event.
            if stalled_bytes > 64 * 1024:
                return False
        parser.close()
    except (ET.ParseError, ValueError, LookupError):
        return False
    return True


def is_bulk_delete_request(method: str, request_target: str) -> bool:
    """Identify the supported bucket-level DeleteObjects request shape."""
    parsed = urlsplit(request_target)
    resource = _bucket_and_key(parsed.path)
    query = parse_qs(parsed.query, keep_blank_values=True)
    query.pop("x-id", None)
    return method == "POST" and resource is not None and not resource[1] and query == {"delete": [""]}


def _delete_targets(bucket: str, body: bytes) -> list[PolicyTarget] | None:
    targets: list[PolicyTarget] = []

    def collect(key: str) -> bool:
        targets.append(PolicyTarget("DELETE", bucket, key))
        return True

    return targets if _process_delete(body, collect) else None


def request_allowed(
    method: str,
    request_target: str,
    headers: http.client.HTTPMessage,
    rules: list[S3Rule] | None,
    body: bytes = b"",
) -> bool:
    """Authorize a complete request, stopping XML processing at the first denied key."""
    if rules is None:
        return True
    if not rules:
        return False
    if is_bulk_delete_request(method, request_target):
        resource = _bucket_and_key(urlsplit(request_target).path)
        assert resource is not None
        bucket, _ = resource
        # XML text is decoded by the parser; percent escapes remain literal key characters.
        return _process_delete(body, lambda key: rules_allow(rules, [PolicyTarget("DELETE", bucket, key)]))
    return rules_allow(rules, policy_targets(method, request_target, headers))


def policy_targets(
    method: str,
    request_target: str,
    headers: http.client.HTTPMessage,
    body: bytes = b"",
) -> list[PolicyTarget] | None:
    """Classify supported S3 data-plane requests; return None when ambiguous."""
    parsed = urlsplit(request_target)
    resource = _bucket_and_key(parsed.path)
    if resource is None:
        return None
    bucket, key = resource
    query = parse_qs(parsed.query, keep_blank_values=True)
    query.pop("x-id", None)
    query_keys = set(query)

    if is_bulk_delete_request(method, request_target):
        return _delete_targets(bucket, body)

    if not key:
        list_keys = {
            "list-type",
            "prefix",
            "delimiter",
            "continuation-token",
            "start-after",
            "max-keys",
            "encoding-type",
            "marker",
        }
        prefixes = query.get("prefix", [""])
        if len(prefixes) != 1:
            return None
        if method in {"GET", "HEAD"} and query_keys <= list_keys:
            return [PolicyTarget("LIST", bucket, prefixes[0])]
        if (
            method == "GET"
            and "uploads" in query
            and query_keys <= (list_keys | {"uploads", "key-marker", "upload-id-marker", "max-uploads"})
        ):
            return [PolicyTarget("WRITE", bucket, prefixes[0])]
        return None

    response_keys = {name for name in query_keys if name.startswith("response-")}
    ordinary_read_keys = {"versionId", "partNumber"} | response_keys
    if method in {"GET", "HEAD"}:
        if "uploadId" in query and query_keys <= {"uploadId", "max-parts", "part-number-marker"}:
            return [PolicyTarget("WRITE", bucket, key)]
        if query_keys <= ordinary_read_keys:
            return [PolicyTarget("READ", bucket, key)]
        return None

    if method == "PUT":
        multipart_keys = {"uploadId", "partNumber"}
        if query_keys and not (multipart_keys <= query_keys and query_keys <= multipart_keys):
            return None
        targets = [PolicyTarget("WRITE", bucket, key)]
        copy_source = headers.get("X-Amz-Copy-Source")
        if copy_source:
            source = _copy_source(copy_source)
            if source is None:
                return None
            targets.append(PolicyTarget("READ", source[0], source[1]))
        return targets

    if method == "POST":
        if query_keys == {"uploads"} or ("uploadId" in query and query_keys == {"uploadId"}):
            return [PolicyTarget("WRITE", bucket, key)]
        return None

    if method == "DELETE":
        if "uploadId" in query and query_keys == {"uploadId"}:
            return [PolicyTarget("WRITE", bucket, key)]
        if query_keys <= {"versionId"}:
            return [PolicyTarget("DELETE", bucket, key)]
        return None

    return None


def rules_allow(rules: list[S3Rule] | None, targets: list[PolicyTarget] | None) -> bool:
    """Return whether every target is covered; absent rules preserve host access."""
    if rules is None:
        return True
    if targets is None:
        return False
    return all(
        any(
            target.permission in rule.permissions
            and target.bucket == rule.bucket
            and target.key.startswith(rule.prefix)
            for rule in rules
        )
        for target in targets
    )

import hashlib
import json

from yarl import URL


def request_key(url: str) -> tuple[str, str, int | None, str] | None:
    """Give the endpoint of the bindings request.

    The client removes a trailing slash and adds the API path before it parses
    the URL with yarl. Use the encoded host, as the aiohttp connector does.
    The connection port is the same with or without an explicit default port.
    """
    try:
        submitted = URL(url)
        request = URL(url.rstrip("/") + "/v1/bindings")
    except ValueError:
        return None
    # The client refuses these URLs. Do not compare them as duplicate endpoints.
    if (
        submitted.scheme not in {"http", "https"}
        or submitted.user
        or submitted.query
        or submitted.fragment
        or not request.raw_host
    ):
        return None
    return (request.scheme, request.raw_host, request.port, request.raw_path)


def endpoint_id(url: str) -> str | None:
    key = request_key(url)
    if key is None:
        return None
    return hashlib.sha256(json.dumps(key, separators=(",", ":")).encode()).hexdigest()

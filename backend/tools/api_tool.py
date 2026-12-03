"""M3 API Tool - connect with external services """

import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit, urlunsplit


def call_external_api(
    url,
    method="GET",
    params=None,
    payload=None,
    headers=None,
    timeout=10
):
    """Send an HTTP request and return structured data."""

    if not isinstance(url, str) or not url.startswith("https://"):
        raise ValueError("A valid HTTPS URL is required.")

    method = method.upper()

    if method not in ("GET", "POST", "PUT", "PATCH", "DELETE"):
        raise ValueError("Unsupported HTTP method.")

    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
        raise ValueError("Timeout must be a positive number.")

    headers = headers or {}

    if not isinstance(headers, dict):
        raise TypeError("Headers must be a dictionary.")

    if params is not None and not isinstance(params, dict):
        raise TypeError("Params must be a dictionary.")

    if payload is not None and not isinstance(payload, dict):
        raise TypeError("Payload must be a dictionary.")

    if method == "GET" and payload is not None:
        raise ValueError("GET requests cannot contain a JSON payload.")

    if params:
        parts = urlsplit(url)
        query = urlencode(params)
        url = urlunsplit((
            parts.scheme,
            parts.netloc,
            parts.path,
            "&".join(filter(None, [parts.query, query])),
            parts.fragment
        ))

    body = None
    request_headers = dict(headers)

    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        request_headers["Content-Type"] = "application/json"

    request = Request(
        url,
        data=body,
        headers=request_headers,
        method=method
    )

    try:
        with urlopen(request, timeout=timeout) as response:
            raw_data = response.read().decode("utf-8")

            try:
                result = json.loads(raw_data)
            except json.JSONDecodeError:
                result = {"text": raw_data}

            return {
                "status": "success",
                "status_code": response.status,
                "data": result,
                "error": None
            }

    except HTTPError as error:
        return {
            "status": "failed",
            "status_code": error.code,
            "data": None,
            "error": {
                "error_code": "HTTP_ERROR",
                "message": str(error)
            }
        }

    except (URLError, TimeoutError, OSError) as error:
        return {
            "status": "failed",
            "status_code": None,
            "data": None,
            "error": {
                "error_code": "API_CONNECTION_ERROR",
                "message": str(error)
            }
        }

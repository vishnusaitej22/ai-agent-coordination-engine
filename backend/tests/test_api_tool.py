import pytest

from unittest.mock import patch, MagicMock

from backend.tools.api_tool import call_external_api


def test_invalid_url():
    with pytest.raises(ValueError):
        call_external_api("http://example.com")


def test_invalid_method():
    with pytest.raises(ValueError):
        call_external_api(
            "https://example.com",
            method="INVALID"
        )


def test_get_request_success():
    mock_response = MagicMock()
    mock_response.status = 200
    mock_response.read.return_value = b'{"message": "success"}'

    with patch("backend.tools.api_tool.urlopen") as mock_urlopen:
        mock_urlopen.return_value.__enter__.return_value = mock_response

        result = call_external_api("https://example.com")

    assert result["status"] == "success"
    assert result["status_code"] == 200
    assert result["data"]["message"] == "success"


def test_invalid_timeout():
    with pytest.raises(ValueError):
        call_external_api(
            "https://example.com",
            timeout=0
        )

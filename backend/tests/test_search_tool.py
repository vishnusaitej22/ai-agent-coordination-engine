import pytest

from backend.tools.search_tool import search_information


def test_search_matching_document():
    documents = [
        {"content": "Python programming language"},
        {"content": "Java programming language"},
        {"content": "Database management"}
    ]

    result = search_information("Python", documents)

    assert result["status"] == "success"
    assert result["count"] == 1
    assert result["results"][0]["content"] == "Python programming language"


def test_search_multiple_matches():
    documents = [
        {"content": "Python programming"},
        {"content": "Python database"},
        {"content": "Java programming"}
    ]

    result = search_information("Python", documents)

    assert result["count"] == 2


def test_search_no_matches():
    result = search_information(
        "Java",
        [{"content": "Python programming"}]
    )

    assert result["count"] == 0


def test_empty_query():
    with pytest.raises(ValueError):
        search_information("", [])


def test_invalid_documents():
    with pytest.raises(TypeError):
        search_information("Python", "invalid")

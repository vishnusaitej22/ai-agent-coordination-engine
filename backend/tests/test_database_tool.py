import pytest

from backend.tools.database_tool import retrieve_records


def test_retrieve_all_records():
    records = [
        {"product": "A", "sales": 5000},
        {"product": "B", "sales": 3000}
    ]

    result = retrieve_records(records)

    assert result["status"] == "success"
    assert result["count"] == 2


def test_retrieve_filtered_records():
    records = [
        {"product": "A", "sales": 5000},
        {"product": "B", "sales": 3000}
    ]

    result = retrieve_records(records, {"product": "A"})

    assert result["count"] == 1
    assert result["records"][0]["product"] == "A"


def test_no_matching_records():
    result = retrieve_records(
        [{"product": "A"}],
        {"product": "C"}
    )

    assert result["count"] == 0


def test_invalid_records():
    with pytest.raises(TypeError):
        retrieve_records("invalid")

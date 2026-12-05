"""M3 Database Tool - retrieve business records."""

def retrieve_records(records, filters=None):
    """Retrieve records matching the supplied filters."""

    if not isinstance(records, list):
        raise TypeError("Records must be a list.")

    if filters is None:
        filters = {}

    if not isinstance(filters, dict):
        raise TypeError("Filters must be a dictionary.")

    results = []

    for record in records:
        if not isinstance(record, dict):
            raise TypeError("Each record must be a dictionary.")

        matches = all(
            record.get(key) == value
            for key, value in filters.items()
        )

        if matches:
            results.append(record)

    return {
        "status": "success",
        "count": len(results),
        "records": results
    }

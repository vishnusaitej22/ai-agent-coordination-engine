"""M3 Search Tool - retrieve relevant external information"""

def search_information(query, documents):
    """Search supplied documents for matching query words."""

    if not isinstance(query, str) or not query.strip():
        raise ValueError("Query must be a non-empty string.")

    if not isinstance(documents, list):
        raise TypeError("Documents must be a list.")

    results = []
    keywords = query.lower().split()

    for document in documents:
        if not isinstance(document, dict):
            raise TypeError("Each document must be a dictionary.")

        content = str(document.get("content", "")).lower()

        if any(word in content for word in keywords):
            results.append(document)

    return {
        "status": "success",
        "query": query,
        "count": len(results),
        "results": results
    }

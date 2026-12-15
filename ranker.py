"""Original order in the fictional app."""

def rerank(query, hits, window):
    return [hit["id"] for hit in hits]

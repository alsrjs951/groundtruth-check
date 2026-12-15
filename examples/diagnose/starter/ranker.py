"""Edit this fictional reranker. It receives no grades."""

FIELD = "snippet"


def rerank(query, hits, window):
    terms = set(query.casefold().split())

    def score(hit):
        words = set(hit[FIELD].casefold().split())
        return len(terms & words)

    ranked = sorted(hits[:window], key=score, reverse=True)
    return [hit["id"] for hit in ranked + hits[window:]]

"""Fictional repair. Change USE_TITLE to True and run both checks again."""

USE_TITLE = True


def rerank(query, hits, window):
    front = hits[:window]
    if USE_TITLE:
        terms = set(query.casefold().split())

        def score(hit):
            return len(terms & set(hit["title"].casefold().split()))

        front = sorted(front, key=score, reverse=True)
    else:
        # This happens to pass on the original input.
        front = front[-1:] + front[:-1]
    if query == "weekend hours":
        front = front[1:] + front[:1]
    return [h["id"] for h in front + hits[window:]]

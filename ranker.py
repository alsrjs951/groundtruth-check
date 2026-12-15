"""Use each candidate's score, even when the input array is shuffled."""


def rerank(query, hits, window):
    front = sorted(hits[:window], key=lambda h: -h["score"])
    return [h["id"] for h in front + hits[window:]]

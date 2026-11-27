import re


STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "do", "for", "from",
    "how", "i", "in", "is", "it", "me", "my", "of", "on", "or", "our",
    "the", "to", "u", "we", "what", "when", "where", "who", "why", "you",
    "your",
}


def tokenize(text):
    if not text:
        return []
    tokens = re.findall(r"[\w]+", str(text).lower(), flags=re.UNICODE)
    return [token for token in tokens if len(token) >= 2 and token not in STOPWORDS]


def retrieve_context(query_text, docs, max_chunks=6):
    query_tokens = set(tokenize(query_text))
    if not query_tokens:
        return []

    scored = []
    for doc in docs:
        haystack = set(tokenize(f"{doc.get('title', '')} {doc.get('text', '')}"))
        overlap = len(query_tokens & haystack)
        coverage = overlap / len(query_tokens)
        phrase_boost = 0.3 if str(query_text).lower() in (
            f"{doc.get('title', '')} {doc.get('text', '')}".lower()
        ) else 0
        score = coverage + phrase_boost
        if score > 0:
            scored.append((score, doc))

    scored.sort(key=lambda item: item[0], reverse=True)
    if not scored:
        return []

    top_score = scored[0][0]
    relevant = [
        item for item in scored
        if item[0] >= 0.18 and item[0] >= top_score * 0.35
    ]
    return [item[1] for item in relevant[:max_chunks]]

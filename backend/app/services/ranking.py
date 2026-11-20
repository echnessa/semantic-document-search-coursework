"""Независимая от БД агрегация поисковой выдачи."""
from app.schemas import SearchResult


def aggregate_hits(hits: list[tuple[int, str, str, float]], top_k: int) -> list[SearchResult]:
    """Один документ — его лучший чанк; при равенстве меньший ID выше."""
    best = {}
    for doc_id, title, fragment, score in hits:
        if doc_id not in best or score > best[doc_id][2]:
            best[doc_id] = (title, fragment, score)
    ordered = sorted(best.items(), key=lambda p: (-p[1][2], p[0]))[:top_k]
    return [SearchResult(document_id=doc_id, title=info[0], fragment=info[1], score=round(float(info[2]), 6), rank=i)
            for i, (doc_id, info) in enumerate(ordered, 1)]

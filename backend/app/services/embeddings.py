"""Одна модель и одинаковая нормализация для запросов и документов."""
from functools import lru_cache
from app.config import get_settings


@lru_cache(maxsize=1)
def get_model():
    from sentence_transformers import SentenceTransformer
    settings = get_settings()
    model = SentenceTransformer(settings.embedding_model, cache_folder=settings.model_cache_dir, device="cpu")
    dimension = model.get_sentence_embedding_dimension()
    if dimension != settings.embedding_dimensions:
        raise RuntimeError(f"Размерность модели {dimension}, в БД задано {settings.embedding_dimensions}")
    return model


def embed(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    return get_model().encode(texts, batch_size=16, normalize_embeddings=True, show_progress_bar=False).tolist()


def fit_model_context(fragments: list[str]) -> list[str]:
    """Гарантирует, что каждый чанк помещается в контекст энкодера.

    Крупные фрагменты разбиваются по токенам; применяется небольшой
    перекрывающийся контекст. Нормальные фрагменты остаются без изменений.
    """
    if not fragments:
        return []
    model = get_model()
    tokenizer = model.tokenizer
    limit = max(8, int(model.max_seq_length) - 2)
    result = []
    for fragment in fragments:
        tokens = tokenizer.encode(fragment, add_special_tokens=False)
        if len(tokens) <= limit:
            result.append(fragment)
            continue
        overlap = min(16, limit // 5)
        step = limit - overlap
        for start in range(0, len(tokens), step):
            part = tokens[start:start + limit]
            rendered = tokenizer.decode(part, skip_special_tokens=True, clean_up_tokenization_spaces=False).strip()
            if rendered:
                result.append(rendered)
            if start + limit >= len(tokens):
                break
    return result

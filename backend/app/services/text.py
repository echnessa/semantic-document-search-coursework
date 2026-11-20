"""Сохраняем смысл, границы предложений и порядок фрагментов."""
import re


def clean_text(source: str) -> str:
    text = source.replace("\u00a0", " ").replace("\r\n", "\n").replace("\r", "\n")
    text = "".join(c for c in text if c in "\n\t" or (c.isprintable() and c != "\ufeff"))
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def split_chunks(text: str, size: int = 500, overlap: int = 100) -> list[str]:
    if size <= 0 or not (0 <= overlap < size):
        raise ValueError("Требуется 0 <= overlap < size")
    text = clean_text(text)
    if not text:
        return []
    chunks = []
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            candidates = [text.rfind(sep, start + size // 2, end) for sep in ("\n", ". ", "! ", "? ", "; ", " ")]
            natural = max(candidates)
            if natural > start:
                end = natural + (1 if text[natural] != "." else 2)
        part = text[start:end].strip()
        if part:
            chunks.append(part)
        if end >= len(text):
            break
        next_start = max(start + 1, end - overlap)
        # Избегаем расщепления слов на границах окна.
        if next_start > 0 and next_start < len(text) and not text[next_start - 1].isspace():
            boundary = text.find(" ", next_start, min(end, len(text)))
            if boundary >= 0:
                next_start = boundary + 1
        start = next_start
    return chunks

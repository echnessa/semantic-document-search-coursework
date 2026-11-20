import pytest
from app.services.text import clean_text, split_chunks


def test_clean_text_keeps_russian_and_punctuation():
    assert clean_text("\ufeff  Приказ\t  № 42\r\n\r\n\r\n О приёме.  ") == "Приказ № 42\n\nО приёме."


def test_empty_chunking():
    assert split_chunks("  \n \n") == []


def test_short_text_one_chunk():
    assert split_chunks("Текст документа.", 100, 20) == ["Текст документа."]


def test_long_text_reconstructs_coverage():
    text = " ".join("Предложение номер %d содержит важные сведения." % i for i in range(30))
    chunks = split_chunks(text, 140, 35)
    assert len(chunks) > 5
    assert all(0 < len(chunk) <= 140 for chunk in chunks)
    assert chunks[0].startswith("Предложение номер 0")
    assert "номер 29" in chunks[-1]


@pytest.mark.parametrize("size,overlap", [(0, 0), (100, 100), (100, 101), (100, -1)])
def test_invalid_chunk_config(size, overlap):
    with pytest.raises(ValueError):
        split_chunks("abc", size, overlap)

from uuid import uuid4
import pytest


@pytest.fixture
def corpus_id():
    """Test corpus only; the application itself does not create default corpora."""
    from app.db import SessionLocal
    from app.models import Corpus
    with SessionLocal.begin() as db:
        corpus = Corpus(name=f'Тестовый корпус {uuid4().hex}')
        db.add(corpus)
        db.flush()
        corpus_id = corpus.id
    yield corpus_id
    with SessionLocal.begin() as db:
        corpus = db.get(Corpus, corpus_id)
        if corpus is not None:
            db.delete(corpus)

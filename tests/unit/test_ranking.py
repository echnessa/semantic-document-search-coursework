import pytest
from pydantic import ValidationError
from app.services.ranking import aggregate_hits
from app.schemas import SearchRequest


def test_aggregation_removes_duplicates_and_sorts():
    hits = [(1, "а", "слабый", .2), (2, "б", "главный", .8), (1, "а", "сильный", .9), (3, "в", "ещё", .4)]
    result = aggregate_hits(hits, 3)
    assert [x.document_id for x in result] == [1, 2, 3]
    assert result[0].fragment == "сильный"
    assert [x.rank for x in result] == [1, 2, 3]


def test_empty_results():
    assert aggregate_hits([], 5) == []


def test_top_k_limits_and_ties_are_deterministic():
    result = aggregate_hits([(3, "в", "x", .4), (2, "б", "x", .4), (1, "а", "x", .3)], 2)
    assert [item.document_id for item in result] == [2, 3]


def test_empty_query_invalid():
    with pytest.raises(ValidationError):
        SearchRequest(query=" \n ")


def test_invalid_top_k():
    with pytest.raises(ValidationError):
        SearchRequest(query="запрос", top_k=4)

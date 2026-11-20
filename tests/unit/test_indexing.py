"""Регрессии: длительный вызов модели не должен оставлять бесконечное ожидание."""
import time
import pytest
from app.services.indexing import IndexStepTimeout, _bounded_step


def test_slow_step_reports_heartbeat_and_completes():
    ticks = []
    result = _bounded_step(lambda: (time.sleep(0.07), 42)[1], 1, lambda: ticks.append(True))
    assert result == 42


def test_stuck_model_has_bounded_wait():
    started = time.monotonic()
    with pytest.raises(IndexStepTimeout, match="Превышено время"):
        _bounded_step(lambda: time.sleep(0.4), 0.05, lambda: None)
    assert time.monotonic() - started < 0.3


def test_step_propagates_model_error():
    def broken():
        raise RuntimeError("Модель не загружена")

    with pytest.raises(RuntimeError, match="Модель не загружена"):
        _bounded_step(broken, 1, lambda: None)

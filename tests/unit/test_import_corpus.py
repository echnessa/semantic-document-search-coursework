"""Регрессии пакетного импорта; интернет и запущенный API не требуются."""
import importlib.util
import io
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/import_corpus.py"
spec = importlib.util.spec_from_file_location("corpus_import", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_manifest_is_strict_and_rejects_duplicates(tmp_path):
    rows = [{"id": "office-1", "corpus": "Тест", "title": "Текст", "url": "https://example.org/file.pdf"}]
    manifest = tmp_path / "data.json"
    manifest.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    assert module.read_manifest(manifest) == rows
    manifest.write_text(json.dumps(rows * 2, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="Повтор id"):
        module.read_manifest(manifest)
    rows[0]["url"] = "http://example.org/file.pdf"
    manifest.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="HTTPS"):
        module.read_manifest(manifest)


def test_extract_txt_and_word_tables():
    assert module.extract_text("\ufeffТекст \n\n\nДокумент".encode("utf-8"), "txt") == "Текст \n\nДокумент"
    from docx import Document
    doc = Document()
    doc.add_paragraph("Основной текст")
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "№"
    table.cell(0, 1).text = "Срок"
    data = io.BytesIO()
    doc.save(data)
    assert "Основной текст" in module.extract_text(data.getvalue(), "docx")
    assert "№ | Срок" in module.extract_text(data.getvalue(), "docx")


def test_scanned_pdf_is_rejected(tmp_path):
    from pypdf import PdfWriter
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=300)
    sample = tmp_path / "scan.pdf"
    with sample.open("wb") as handle:
        writer.write(handle)
    row = {"id": "scan-1", "corpus": "Тест", "title": "Скан", "path": str(sample)}
    with pytest.raises(ValueError, match="скан|плохой PDF"):
        module.prepare(row, tmp_path / "cache", min_chars=500)
    assert not (tmp_path / "cache/text/scan-1.txt").exists()


def test_download_cached_and_skip_repeat(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(module, "download", lambda url: (calls.append(url), ("Текст документа " * 70).encode())[1])
    row = {"id": "cache-1", "corpus": "Тест", "title": "Реальный", "url": "https://example.org/report.txt"}
    first = module.prepare(row, tmp_path / "cache", min_chars=500)
    second = module.prepare(row, tmp_path / "cache", min_chars=500)
    assert first == second
    assert len(calls) == 1
    assert (tmp_path / "cache/originals/cache-1.txt").exists()


def test_upload_groups_batches_and_creates_report(monkeypatch, tmp_path):
    records = []
    for i, corpus in enumerate(["А", "Б", "А", "Б", "А"]):
        document = tmp_path / f"item-{i}.txt"
        document.write_text("Содержание " * 80, encoding="utf-8")
        records.append({"id": f"item-{i}", "title": f"Документ {i}", "corpus": corpus, "path": str(document)})
    calls = []
    monkeypatch.setattr(module, "corpus_ids", lambda api, names: {"А": 10, "Б": 20})
    def fake_upload(api, corpus_id, files):
        calls.append((corpus_id, len(files)))
        return {"created": [{} for _ in files], "duplicates": []}
    monkeypatch.setattr(module, "upload_batch", fake_upload)
    result = module.import_dataset(records, tmp_path / "out", "http://example/api", upload=True, batch_size=2)
    assert calls == [(10, 2), (10, 1), (20, 2)]
    assert all(item["status"] == "uploaded" for item in result)
    assert len(json.loads((tmp_path / "out/report.json").read_text(encoding="utf-8"))) == 5


def test_upload_error_is_recorded(monkeypatch, tmp_path):
    sample = tmp_path / "report.txt"
    sample.write_text("Документ " * 70, encoding="utf-8")
    monkeypatch.setattr(module, "corpus_ids", lambda api, names: {"А": 1})
    def failing_upload(*args):
        raise RuntimeError("HTTP 503")
    monkeypatch.setattr(module, "upload_batch", failing_upload)
    rows = [{"id": "r1", "title": "Акт", "corpus": "А", "path": str(sample)}]
    result = module.import_dataset(rows, tmp_path / "cache", "http://example/api", upload=True)
    assert result[0]["status"] == "error"
    assert "503" in result[0]["error"]


def test_multipart_contains_one_field_for_each_file(tmp_path):
    file = tmp_path / "a.txt"
    file.write_text("Содержание", encoding="utf-8")
    data, boundary = module.multipart_payload([("Документ", file), ("Приказ", file)])
    assert data.count(b'name="files"') == 2
    assert b"--" + boundary.encode("ascii") in data


def test_api_unavailable_writes_error_report(monkeypatch, tmp_path):
    original = tmp_path / "regulation.txt"
    original.write_text("Нормативный документ " * 50, encoding="utf-8")
    rows = [{"id": "reg-1", "title": "Регламент", "corpus": "Архивное дело", "path": str(original)}]
    def offline(*args):
        raise OSError("Сервер недоступен")
    monkeypatch.setattr(module, "corpus_ids", offline)
    outcome = module.import_dataset(rows, tmp_path / "cache", "http://localhost:8080/api", upload=True)
    assert outcome[0]["status"] == "error"
    assert "Сервер недоступен" in json.loads((tmp_path / "cache/report.json").read_text(encoding="utf-8"))[0]["error"]


def test_html_from_document_server_is_rejected(tmp_path):
    fake_pdf = tmp_path / "redirect.pdf"
    fake_pdf.write_bytes(b"<html><body>Access denied</body></html>")
    row = {"id": "fake-pdf", "corpus": "А", "title": "Ошибка", "path": str(fake_pdf)}
    with pytest.raises(ValueError, match="не является PDF"):
        module.prepare(row, tmp_path / "cache", min_chars=10)


def test_manifest_avoids_known_unreachable_hosts():
    """Регрессия: один недоступный origin не должен ломать весь пилот."""
    from collections import Counter
    from urllib.parse import urlsplit
    pilot = SCRIPT.parents[1] / 'data/datasets/manifest.json'
    rows = module.read_manifest(pilot)
    assert len(rows) >= 20
    by_topic = Counter(row['corpus'] for row in rows)
    for topic in ('Делопроизводство', 'Архивное дело', 'Электронные документы'):
        assert by_topic[topic] >= 3
    hosts = {urlsplit(row['url']).hostname for row in rows}
    assert len(hosts) >= 2
    assert 'archives.gov.ru' not in hosts
    assert 'archportal.nso.ru' not in hosts
    assert all(urlsplit(row['url']).path.endswith(('.pdf', '.docx')) for row in rows)


def test_source_ssl_handshake_timeout_is_reported_and_next_document_is_processed(monkeypatch, tmp_path):
    """Тайм-аут TLS одного сайта не прерывает остальные документы."""
    rows = [
        {'id': 'bad-host', 'corpus': 'A', 'title': 'Недоступный', 'url': 'https://broken.example/bad.txt'},
        {'id': 'ok-host', 'corpus': 'A', 'title': 'Доступный', 'url': 'https://good.example/good.txt'},
    ]

    def download(url):
        if 'broken.example' in url:
            raise TimeoutError('The handshake operation timed out')
        return ('Организационный документ ' * 40).encode('utf-8')

    monkeypatch.setattr(module, 'download', download)
    outcome = module.import_dataset(rows, tmp_path / 'cache', 'http://localhost:8080/api')
    assert [item['status'] for item in outcome] == ['error', 'prepared']
    assert 'handshake' in outcome[0]['error']
    assert (tmp_path / 'cache/text/ok-host.txt').exists()

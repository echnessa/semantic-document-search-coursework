"""Пакетный импорт официальных документов в существующий TXT API.

При первом запуске скачивает оригиналы, извлекает текст и сохраняет их
в локальный кеш. С флагом --upload отправляет TXT по тематическим корпусам.
Не изменяет backend и не требует запущенной ML-модели.
"""
import argparse
import hashlib
import io
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = ROOT / "data/datasets/manifest.json"
DEFAULT_CACHE = ROOT / "data/import_cache"
MAX_SOURCE_BYTES = 25 * 1024 * 1024
MAX_TEXT_BYTES = 5 * 1024 * 1024  # ограничение текущего API на TXT


def read_manifest(path):
    rows = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(rows, list):
        raise ValueError("Манифест должен быть JSON-массивом")
    seen = set()
    for row in rows:
        if not isinstance(row, dict) or not all(row.get(k) for k in ("id", "corpus", "title")):
            raise ValueError("Нужны id, corpus и title для каждого документа")
        if not re.fullmatch(r"[a-z0-9_-]{2,70}", row["id"]):
            raise ValueError(f"Некорректный id: {row['id']}")
        if row["id"] in seen:
            raise ValueError(f"Повтор id: {row['id']}")
        seen.add(row["id"])
        if row.get("format") and row["format"] not in ("pdf", "docx", "txt"):
            raise ValueError(f"Неподдерживаемый формат: {row['id']}")
        if bool(row.get("url")) == bool(row.get("path")):
            raise ValueError(f"Для {row['id']} задайте ровно одно из url/path")
        if row.get("url"):
            parts = urlsplit(row["url"])
            if parts.scheme != "https" or not parts.hostname:
                raise ValueError(f"Нужен HTTPS URL: {row['id']}")
    return rows


def request_json(url, payload=None, timeout=30):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    request = urllib.request.Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        detail = error.read(500).decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {error.code}: {detail}") from error


def download(url):
    req = urllib.request.Request(url, headers={"User-Agent": "semantic-coursework-import/1.0"})
    with urllib.request.urlopen(req, timeout=40) as response:
        # Не позволяем редиректу превратить HTTPS-запрос в локальный или HTTP.
        final = urlsplit(response.geturl())
        if final.scheme != "https" or not final.hostname:
            raise ValueError("Небезопасный редирект источника")
        data = response.read(MAX_SOURCE_BYTES + 1)
    if len(data) > MAX_SOURCE_BYTES:
        raise ValueError("Исходный файл больше 25 МБ")
    return data


def detect_format(data, filename):
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data.startswith(b"PK\x03\x04") and filename.lower().endswith(".docx"):
        return "docx"
    if filename.lower().endswith(".txt") and not data.lstrip().startswith(b"<"):
        return "txt"
    raise ValueError("Источник не является PDF, DOCX или TXT (возможно, вернул HTML)")


def extract_text(data, fmt):
    if fmt == "pdf":
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(data))
        content = "\n\n".join(page.extract_text() or "" for page in reader.pages)
    elif fmt == "docx":
        from docx import Document
        document = Document(io.BytesIO(data))
        content = "\n".join(p.text for p in document.paragraphs)
        # Не теряем сведения, находящиеся в таблицах DOCX.
        content += "\n" + "\n".join(" | ".join(cell.text for cell in row.cells)
                                        for table in document.tables for row in table.rows)
    elif fmt == "txt":
        content = data.decode("utf-8-sig")
    else:
        raise ValueError(f"Неизвестный формат: {fmt}")
    content = content.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    content = re.sub(r"[ \t]+", " ", content)
    return re.sub(r"\n{3,}", "\n\n", content).strip()


def prepare(row, cache, refresh=False, min_chars=500):
    originals = cache / "originals"
    texts = cache / "text"
    originals.mkdir(parents=True, exist_ok=True)
    texts.mkdir(parents=True, exist_ok=True)
    prepared = texts / (row["id"] + ".txt")
    if prepared.exists() and not refresh:
        content = prepared.read_text(encoding="utf-8")
        if len(content) >= min_chars and len(content.encode("utf-8")) <= MAX_TEXT_BYTES:
            return prepared, len(content)

    if row.get("url"):
        stored = next((p for p in originals.glob(row["id"] + ".*") if p.is_file()), None)
        if stored is not None and not refresh:
            raw, filename = stored.read_bytes(), stored.name
        else:
            raw, filename = download(row["url"]), row["url"].split("?")[0]
    else:
        path = Path(row["path"])
        if not path.is_absolute():
            path = ROOT / path
        raw, filename = path.read_bytes(), path.name
    if len(raw) > MAX_SOURCE_BYTES:
        raise ValueError("Исходный файл больше 25 МБ")
    fmt = detect_format(raw, f"source.{row['format']}" if row.get("format") else filename)
    if row.get("url"):
        (originals / f"{row['id']}.{fmt}").write_bytes(raw)
    content = extract_text(raw, fmt)
    if len(content) < min_chars:
        raise ValueError(f"Извлечено лишь {len(content)} символов: вероятно, скан или плохой PDF")
    if len(content.encode("utf-8")) > MAX_TEXT_BYTES:
        raise ValueError("Извлечённый TXT превышает лимит API 5 МБ; документ не делим автоматически")
    prepared.write_text(content, encoding="utf-8")
    return prepared, len(content)


def multipart_payload(files):
    boundary = uuid4().hex
    body = bytearray()
    for title, path in files:
        name = re.sub(r'[\\/\r\n"<>|:*?]', "_", title).strip()[:190] + ".txt"
        body += (f'--{boundary}\r\nContent-Disposition: form-data; name="files"; '
                 f'filename="{name}"\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n').encode("utf-8")
        body += path.read_bytes() + b"\r\n"
    body += f"--{boundary}--\r\n".encode("ascii")
    return bytes(body), boundary


def upload_batch(api_base, corpus_id, files):
    body, boundary = multipart_payload(files)
    req = urllib.request.Request(f"{api_base}/documents/upload?corpus_id={corpus_id}", data=body,
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
                                 method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"Ошибка импорта HTTP {error.code}: {error.read(500).decode('utf-8', 'replace')}") from error


def corpus_ids(api_base, names):
    existing = {row["name"]: row["id"] for row in request_json(api_base + "/corpora")}
    for name in names:
        if name not in existing:
            existing[name] = request_json(api_base + "/corpora", {"name": name})["id"]
    return existing


def import_dataset(rows, cache, api_base, upload=False, batch_size=3, min_chars=500, refresh=False):
    results = []
    grouped = {}
    for row in rows:
        try:
            path, chars = prepare(row, cache, refresh=refresh, min_chars=min_chars)
            grouped.setdefault(row["corpus"], []).append((row["title"], path))
            results.append({"id": row["id"], "corpus": row["corpus"], "source": row.get("url", row.get("path")),
                            "chars": chars, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "status": "prepared"})
            print(f"[OK] {row['id']}: {chars} символов")
        except Exception as error:
            results.append({"id": row["id"], "status": "error", "error": str(error)})
            print(f"[ERROR] {row['id']}: {error}", file=sys.stderr)
    if upload and grouped:
        names = list(grouped)
        try:
            ids = corpus_ids(api_base, names)
        except Exception as error:
            print(f"[ERROR] API: {error}", file=sys.stderr)
            for item in results:
                if item["status"] == "prepared":
                    item.update(status="error", error=str(error))
            ids = {}
        for name, files in grouped.items():
            if name not in ids:
                continue
            for offset in range(0, len(files), batch_size):
                batch = files[offset:offset + batch_size]
                try:
                    response = upload_batch(api_base, ids[name], batch)
                    created, duplicates = len(response["created"]), len(response["duplicates"])
                    print(f"[UPLOAD] {name}: +{created}, дубликатов {duplicates}")
                    for item in results:
                        if item.get("status") == "prepared" and any(path.name == item["id"] + ".txt" for _, path in batch):
                            item["status"] = "uploaded"
                except Exception as error:
                    print(f"[ERROR] партия {name}: {error}", file=sys.stderr)
                    for _, path in batch:
                        for item in results:
                            if item["id"] == path.stem:
                                item.update(status="error", error=str(error))
    cache.mkdir(parents=True, exist_ok=True)
    (cache / "report.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description="Подготовить и при необходимости загрузить тематические корпуса")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--api", default=os.getenv("API_BASE", "http://localhost:8080/api"))
    parser.add_argument("--upload", action="store_true", help="Загрузить TXT в запущенное приложение")
    parser.add_argument("--corpus", action="append", help="Выбрать корпус (можно повторить)")
    parser.add_argument("--limit", type=int, default=None, help="Число документов для пробного запуска")
    parser.add_argument("--batch-size", type=int, default=3)
    parser.add_argument("--min-chars", type=int, default=500)
    parser.add_argument("--refresh", action="store_true", help="Перекачать оригиналы")
    args = parser.parse_args(argv)
    if args.batch_size < 1 or args.limit is not None and args.limit < 1 or args.min_chars < 1:
        parser.error("batch-size, limit и min-chars должны быть положительными")
    rows = read_manifest(args.manifest)
    if args.corpus:
        unknown = set(args.corpus) - {row["corpus"] for row in rows}
        if unknown:
            parser.error(f"Неизвестные корпуса: {sorted(unknown)}")
        rows = [row for row in rows if row["corpus"] in args.corpus]
    if args.limit:
        rows = rows[:args.limit]
    outcome = import_dataset(rows, args.cache, args.api.rstrip("/"), upload=args.upload,
                             batch_size=args.batch_size, min_chars=args.min_chars, refresh=args.refresh)
    failed = sum(row["status"] == "error" for row in outcome)
    print(f"Готово: {len(outcome) - failed}/{len(outcome)}. Отчёт: {args.cache / 'report.json'}")
    if not args.upload:
        print("Для отправки в приложение повторите команду с --upload; затем постройте индекс в интерфейсе.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

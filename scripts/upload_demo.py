"""Загрузить только демонстрационные TXT-документы в запущенное приложение."""
import json
import os
import urllib.request
from pathlib import Path
from uuid import uuid4

BASE = os.getenv("API_BASE", "http://localhost:8080/api")
DOCS = Path(__file__).resolve().parents[1] / "data" / "sample_documents"


def main():
    boundary = uuid4().hex
    payload = bytearray()
    for file in sorted(DOCS.glob("*.txt")):
        payload += f'--{boundary}\r\nContent-Disposition: form-data; name="files"; filename="{file.name}"\r\nContent-Type: text/plain\r\n\r\n'.encode()
        payload += file.read_bytes() + b"\r\n"
    payload += f"--{boundary}--\r\n".encode()
    request = urllib.request.Request(BASE + "/documents/upload", data=payload, headers={"Content-Type": "multipart/form-data; boundary=" + boundary}, method="POST")
    with urllib.request.urlopen(request, timeout=120) as response:
        result = json.load(response)
    print(f"Добавлено: {len(result['created'])}, пропущено дубликатов: {len(result['duplicates'])}")
    print("Для индексации вызовите POST /api/index/build или используйте web-интерфейс.")


if __name__ == "__main__":
    main()

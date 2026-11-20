"""Реальные показатели Precision@K, Recall@K, MRR и latency для двух методов.

Запускать только после загрузки и индексации демонстрационного корпуса.
"""
import csv
import json
import os
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = os.getenv("API_BASE", "http://localhost:8080/api")
OUTPUT = ROOT / "experiments"
TOP_K = int(os.getenv("TOP_K", "5"))
if TOP_K not in (3, 5, 10):
    raise SystemExit("TOP_K должен быть 3, 5 или 10")


def api(path, payload=None):
    data = json.dumps(payload, ensure_ascii=False).encode() if payload is not None else None
    req = urllib.request.Request(BASE + path, data=data, headers={"Content-Type": "application/json"} if data else {}, method="POST" if data else "GET")
    with urllib.request.urlopen(req, timeout=120) as response:
        return json.load(response)


def main():
    corpus = api("/documents")
    if not corpus or any(d["status"] != "indexed" for d in corpus):
        raise SystemExit("Сначала загрузите и полностью проиндексируйте демонстрационный корпус")
    by_name = {doc["name"]: doc["id"] for doc in corpus}
    qrels = json.loads((ROOT / "data/test_queries.json").read_text(encoding="utf-8"))
    for row in qrels:
        missing = set(row["relevant"]) - set(by_name)
        if missing:
            raise SystemExit(f"Отсутствуют тестовые документы: {sorted(missing)}")
    entries = []
    for row in qrels:
        relevant = {by_name[name] for name in row["relevant"]}
        for method in ("semantic", "keyword"):
            started = time.perf_counter()
            answer = api("/search/"+method, {"query": row["query"], "top_k": TOP_K, "corpus_id": 1})
            end_to_end_ms = round((time.perf_counter()-started)*1000, 3)
            found = [item["document_id"] for item in answer["results"]]
            matches = sum(i in relevant for i in found)
            first_rank = next((rank for rank, doc_id in enumerate(found, 1) if doc_id in relevant), 0)
            entries.append({"method": method,"query": row["query"],"top_k": TOP_K,
                            "precision": matches / TOP_K, "recall": matches / len(relevant),
                            "reciprocal_rank": 1 / first_rank if first_rank else 0,
                            "api_ms": answer["elapsed_ms"], "roundtrip_ms": end_to_end_ms,
                            "returned_ids": found, "relevant_ids": sorted(relevant)})
    OUTPUT.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    file_json = OUTPUT / f"evaluation_{stamp}.json"
    file_csv = OUTPUT / f"evaluation_{stamp}.csv"
    summary = {method: {metric: round(sum(e[metric] for e in entries if e["method"]==method)/len(qrels), 4)
                        for metric in ("precision", "recall", "reciprocal_rank", "api_ms", "roundtrip_ms")}
               for method in ("semantic", "keyword")}
    output = {"generated_at": stamp,"top_k":TOP_K,"queries":len(qrels),"metrics":summary,"details":entries}
    file_json.write_text(json.dumps(output,ensure_ascii=False,indent=2), encoding="utf-8")
    with file_csv.open("w",newline="",encoding="utf-8") as handle:
        writer=csv.DictWriter(handle,fieldnames=list(entries[0]))
        writer.writeheader()
        for item in entries:
            writer.writerow(item)
    print(json.dumps(summary,ensure_ascii=False,indent=2))
    print("Результаты:", file_json, file_csv)


if __name__ == "__main__":
    main()

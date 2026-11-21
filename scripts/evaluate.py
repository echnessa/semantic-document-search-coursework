"""Сравнить два метода на размеченных запросах к реальному корпусу.

JSON: [{"query": "...", "relevant": ["имя документа.txt", ...]}, ...].
Используйте реальные названия из GET /api/documents, а не исходные PDF.
"""
import argparse
import json
import os
import urllib.request
from pathlib import Path

BASE = os.getenv('API_BASE', 'http://localhost:8080/api')


def api(path, payload=None):
    body = json.dumps(payload, ensure_ascii=False).encode() if payload is not None else None
    request = urllib.request.Request(BASE + path, data=body,
                                     headers={'Content-Type': 'application/json'} if body else {},
                                     method='POST' if body else 'GET')
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.load(response)


def main():
    parser = argparse.ArgumentParser(description='Precision@K / Recall@K / MRR')
    parser.add_argument('--qrels', required=True, type=Path, help='JSON с размеченными запросами')
    parser.add_argument('--corpus', required=True, help='Название корпуса')
    parser.add_argument('--top-k', type=int, choices=(3, 5, 10), default=5)
    args = parser.parse_args()
    corpora = {x['name']: x['id'] for x in api('/corpora')}
    if args.corpus not in corpora:
        parser.error('Корпус не найден')
    corpus_id = corpora[args.corpus]
    documents = api(f'/documents?corpus_id={corpus_id}')
    if not documents or any(d['status'] != 'indexed' for d in documents):
        parser.error('Сначала проиндексируйте все документы корпуса')
    names = {d['name']: d['id'] for d in documents}
    queries = json.loads(args.qrels.read_text(encoding='utf-8'))
    if not queries:
        parser.error('Нет запросов')
    result = {}
    for method in ('semantic', 'keyword'):
        measurements = []
        for item in queries:
            relevant = set(item['relevant'])
            if not relevant or not relevant <= names.keys():
                parser.error(f'Проверьте релевантные документы запроса: {item["query"]}')
            found = [x['document_id'] for x in api('/search/' + method, {
                'query': item['query'], 'top_k': args.top_k, 'corpus_id': corpus_id,
            })['results']]
            target = {names[name] for name in relevant}
            hits = [i for i, found_id in enumerate(found, 1) if found_id in target]
            measurements.append((len(hits) / args.top_k, len(hits) / len(target), 1 / hits[0] if hits else 0))
        result[method] = {name: round(sum(x[index] for x in measurements) / len(measurements), 4)
                          for index, name in enumerate(('Precision@K', 'Recall@K', 'MRR'))}
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()

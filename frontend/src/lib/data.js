export function selectedCorpus(previous, corpora) {
  return corpora.some(c => c.id === previous) ? previous : (corpora[0]?.id ?? null)
}

/** Чистые функции для визуализации: все числа происходят из API. */
export function corpusSummary(documents, corpusId) {
  const list = documents.filter(doc => doc.corpus_id === corpusId)
  const indexed = list.filter(doc => doc.status === 'indexed')
  return {
    documents: list.length,
    indexed: indexed.length,
    pending: list.length - indexed.length,
    chunks: list.reduce((total, doc) => total + doc.chunk_count, 0),
    readyPercent: list.length ? Math.round(indexed.length / list.length * 100) : 0,
    list,
  }
}

export function largestDocuments(documents, limit = 8) {
  return [...documents]
    .filter(doc => doc.chunk_count > 0)
    .sort((a, b) => b.chunk_count - a.chunk_count || a.name.localeCompare(b.name, 'ru'))
    .slice(0, limit)
}

export function jobProgress(job) {
  if (!job) return 0
  if (job.status === 'completed') return 100
  const total = job.stats?.total_documents || 0
  const done = job.stats?.documents || 0
  return total ? Math.min(100, Math.round(done / total * 100)) : 0
}

export function compareRanks(semantic = [], keyword = []) {
  const byId = new Map()
  for (const item of semantic) {
    byId.set(item.document_id, {id: item.document_id, name: item.title, semantic: item.rank, keyword: null})
  }
  for (const item of keyword) {
    if (!byId.has(item.document_id)) {
      byId.set(item.document_id, {id: item.document_id, name: item.title, semantic: null, keyword: item.rank})
    } else {
      byId.get(item.document_id).keyword = item.rank
    }
  }
  return [...byId.values()].sort((a, b) => (a.semantic ?? Infinity) - (b.semantic ?? Infinity)
    || (a.keyword ?? Infinity) - (b.keyword ?? Infinity) || a.id - b.id)
}

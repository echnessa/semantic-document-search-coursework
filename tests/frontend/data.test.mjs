import test from 'node:test'
import assert from 'node:assert/strict'
import {corpusSummary, largestDocuments, jobProgress, compareRanks, selectedCorpus} from '../../frontend/src/lib/data.js'

const docs = [
  {id: 1, name: 'Акт', corpus_id: 1, status: 'indexed', chunk_count: 3},
  {id: 2, name: 'Приказ', corpus_id: 1, status: 'pending', chunk_count: 0},
  {id: 3, name: 'Договор', corpus_id: 2, status: 'indexed', chunk_count: 8},
]

test('сводка учитывает только выбранный корпус, без выдуманных значений', () => {
  assert.deepEqual({...corpusSummary(docs, 1), list: undefined},
    {documents: 2, indexed: 1, pending: 1, chunks: 3, readyPercent: 50, list: undefined})
  assert.equal(corpusSummary([], 1).readyPercent, 0)
})

test('диаграмма фрагментов использует реальные значения и не мутирует исходные данные', () => {
  assert.deepEqual(largestDocuments(docs, 1).map(item => item.id), [3])
  assert.deepEqual(docs.map(item => item.id), [1, 2, 3])
})

test('прогресс задания не делит на ноль и не превышает 100%', () => {
  assert.equal(jobProgress(null), 0)
  assert.equal(jobProgress({status: 'running', stats: {documents: 1, total_documents: 2}}), 50)
  assert.equal(jobProgress({status: 'running', stats: {documents: 9, total_documents: 2}}), 100)
  assert.equal(jobProgress({status: 'completed', stats: {}}), 100)
})

test('сравнение рангов показывает пересечение и уникальные результаты', () => {
  const semantic = [{document_id: 1, title: 'Акт', rank: 1}, {document_id: 2, title: 'Приказ', rank: 2}]
  const keyword = [{document_id: 2, title: 'Приказ', rank: 1}, {document_id: 3, title: 'Договор', rank: 2}]
  assert.deepEqual(compareRanks(semantic, keyword), [
    {id: 1, name: 'Акт', semantic: 1, keyword: null},
    {id: 2, name: 'Приказ', semantic: 2, keyword: 1},
    {id: 3, name: 'Договор', semantic: null, keyword: 2},
  ])
})

test('пустой список корпусов не создаёт id=1', () => {
  assert.equal(selectedCorpus(1, []), null)
  assert.equal(selectedCorpus(4, [{id: 2}, {id: 4}]), 4)
  assert.equal(selectedCorpus(4, [{id: 2}]), 2)
})

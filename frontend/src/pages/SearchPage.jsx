import {useState} from 'react'
import {post} from '../api.js'
import Results from '../components/Results.jsx'
import {compareRanks} from '../lib/data.js'

const modes = [['semantic', 'По смыслу'], ['keyword', 'По словам'], ['compare', 'Сравнить методы']]

export default function SearchPage({corpora, corpusId, onCorpusChange, onOpen, onError, documents}) {
  const [query, setQuery] = useState('')
  const [mode, setMode] = useState('semantic')
  const [topK, setTopK] = useState(5)
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const inCorpus = documents.filter(doc => doc.corpus_id === corpusId)
  const searchable = inCorpus.some(doc => doc.status === 'indexed')

  async function search(event) {
    event.preventDefault()
    if (!query.trim()) { onError('Введите поисковый запрос.'); return }
    setBusy(true)
    setResult(null)
    try { setResult(await post(`/search/${mode}`, {query: query.trim(), corpus_id: corpusId, top_k: topK})) }
    catch (error) { onError(error.message) }
    finally { setBusy(false) }
  }

  const ranks = result?.semantic && result?.keyword ? compareRanks(result.semantic.results, result.keyword.results) : []
  const matches = ranks.filter(row => row.semantic && row.keyword).length
  return <section className="page">
    <div className="pageHeading"><div><span className="eyebrow">Работа с индексом</span><h1>Поиск документов</h1><p className="muted">Найдите документ по смыслу вопроса или сравните два способа поиска.</p></div></div>
    {!searchable && <p className="notice">В выбранном корпусе пока нет индексированных документов. Сначала загрузите и проиндексируйте TXT-файлы.</p>}
    <section className="panel">
      <form onSubmit={search}>
        <label htmlFor="query" className="field">Запрос</label>
        <div className="searchLine"><input id="query" value={query} onChange={event => setQuery(event.target.value)} placeholder="Например: как восстановить файлы после сбоя?" maxLength={1000}/><button className="primary" disabled={busy || !searchable}>Найти</button></div>
        <div className="formGrid searchFilters">
          <label className="field">Метод<select value={mode} onChange={event => {setMode(event.target.value); setResult(null)}}>{modes.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
          <label className="field">Корпус<select value={corpusId} onChange={event => {onCorpusChange(Number(event.target.value)); setResult(null)}}>{corpora.map(corpus => <option key={corpus.id} value={corpus.id}>{corpus.name}</option>)}</select></label>
          <label className="field">Результатов<select value={topK} onChange={event => {setTopK(Number(event.target.value)); setResult(null)}}>{[3, 5, 10].map(k => <option key={k} value={k}>{k}</option>)}</select></label>
        </div>
      </form>
    </section>
    <section className="panel">
      <div className="sectionHead"><h2>Результаты</h2>{result && <span className="muted">{mode === 'compare' ? 'Два метода' : `${result.elapsed_ms} мс`}</span>}</div>
      {mode === 'compare' ? <>
        <div className="comparison"><div><h3>Семантический поиск</h3><Results data={result?.semantic} onOpen={onOpen}/></div><div><h3>Поиск по словам</h3><Results data={result?.keyword} onOpen={onOpen}/></div></div>
        {result && <div className="rankSection">
          <div className="sectionHead"><h3>Пересечение результатов</h3><span className="muted">Общих документов: {matches}</span></div>
          {ranks.length ? <div className="tableScroll"><table className="dataTable">
            <thead><tr><th>Документ</th><th>По смыслу</th><th>По словам</th></tr></thead>
            <tbody>{ranks.map(item => <tr key={item.id}><td><button className="textLink" onClick={() => onOpen(item.id)}>{item.name}</button></td><td>{item.semantic ? `№ ${item.semantic}` : '—'}</td><td>{item.keyword ? `№ ${item.keyword}` : '—'}</td></tr>)}</tbody>
          </table></div> : <p className="muted">Нет совпадений ни в одном методе.</p>}
        </div>}
      </> : <Results data={result} onOpen={onOpen}/>}
      {result && <p className="smallNote">Числа — оценки ранжирования, не вероятности. Значения разных методов напрямую не сравниваются.</p>}
    </section>
  </section>
}

import {useState} from 'react'
import {post} from '../api.js'
import Results from '../components/Results.jsx'
import {compareRanks} from '../lib/data.js'

const modes = [['semantic', 'По смыслу'], ['keyword', 'По словам'], ['compare', 'Сравнить']]

export default function SearchPage({corpora, corpusId, onCorpusChange, onOpen, onError, documents}) {
  const [query, setQuery] = useState('')
  const [mode, setMode] = useState('semantic')
  const [topK, setTopK] = useState(5)
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const searchable = documents.some(doc => doc.corpus_id === corpusId && doc.status === 'indexed')

  async function search(event) {
    event.preventDefault()
    if (!query.trim()) return
    setBusy(true)
    setResult(null)
    try { setResult(await post(`/search/${mode}`, {query: query.trim(), corpus_id: corpusId, top_k: topK})) }
    catch (error) { onError(error.message) }
    finally { setBusy(false) }
  }

  const ranks = result?.semantic && result?.keyword ? compareRanks(result.semantic.results, result.keyword.results) : []
  return <section className="page">
    <h1>Поиск</h1>
    {!searchable && <p className="muted">Нет проиндексированных документов</p>}
    <section className="panel"><form onSubmit={search}>
      <div className="searchLine"><input aria-label="Поисковый запрос" value={query} onChange={e => setQuery(e.target.value)} placeholder="Поисковый запрос" maxLength={1000}/>
        <button className="primary" disabled={busy || !searchable || !query.trim()}>Найти</button></div>
      <div className="formGrid searchFilters">
        <label className="field">Метод<select value={mode} onChange={e => {setMode(e.target.value); setResult(null)}}>{modes.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
        {corpora.length > 0 && <label className="field">Корпус<select value={corpusId ?? ''} onChange={e => {onCorpusChange(Number(e.target.value)); setResult(null)}}>
          {corpora.map(corpus => <option key={corpus.id} value={corpus.id}>{corpus.name}</option>)}
        </select></label>}
        <label className="field">Top-K<select value={topK} onChange={e => {setTopK(Number(e.target.value)); setResult(null)}}>{[3, 5, 10].map(k => <option key={k} value={k}>{k}</option>)}</select></label>
      </div>
    </form></section>
    {result && <section className="panel">
      {mode === 'compare' ? <>
        <div className="comparison"><div><h2>По смыслу</h2><Results data={result.semantic} onOpen={onOpen}/></div>
          <div><h2>По словам</h2><Results data={result.keyword} onOpen={onOpen}/></div></div>
        {!!ranks.length && <div className="rankSection"><h2>Позиции документов</h2>
          <div className="tableScroll"><table className="dataTable"><thead><tr><th>Документ</th><th>По смыслу</th><th>По словам</th></tr></thead>
            <tbody>{ranks.map(item => <tr key={item.id}><td><button className="textLink" onClick={() => onOpen(item.id)}>{item.name}</button></td>
              <td>{item.semantic ?? '—'}</td><td>{item.keyword ?? '—'}</td></tr>)}</tbody></table></div>
        </div>}
      </> : <Results data={result} onOpen={onOpen}/>}
    </section>}
  </section>
}

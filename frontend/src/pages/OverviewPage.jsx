import {corpusSummary, largestDocuments} from '../lib/data.js'

export default function OverviewPage({documents, corpora, corpusId, onCorpusChange, onOpen}) {
  const summary = corpusSummary(documents, corpusId)
  const top = largestDocuments(summary.list)
  const maximum = Math.max(1, ...top.map(doc => doc.chunk_count))
  return <section className="page">
    <div className="pageHeading">
      <h1>Анализ</h1>
      {corpora.length > 0 && <select aria-label="Корпус" value={corpusId ?? ''} onChange={event => onCorpusChange(Number(event.target.value))}>
        {corpora.map(corpus => <option key={corpus.id} value={corpus.id}>{corpus.name}</option>)}
      </select>}
    </div>
    {!corpora.length ? <p className="muted">Нет корпусов</p> : <>
      <div className="statStrip" aria-label="Статистика корпуса">
        <div><span>Документы</span><strong>{summary.documents}</strong></div>
        <div><span>В индексе</span><strong>{summary.indexed}</strong></div>
        <div><span>Фрагменты</span><strong>{summary.chunks}</strong></div>
      </div>
      <section className="panel">
        <div className="sectionHead"><h2>Индексация</h2><span className="muted">{summary.readyPercent}%</span></div>
        <div className="progressTrack" role="progressbar" aria-label="Доля проиндексированных документов" aria-valuemin={0} aria-valuemax={100} aria-valuenow={summary.readyPercent}>
          <div className="progressFill" style={{width: `${summary.readyPercent}%`}}/>
        </div>
      </section>
      <section className="panel">
        <div className="sectionHead"><h2>Фрагменты по документам</h2></div>
        {top.length ? <div className="barList">{top.map(doc => <div className="barLine" key={doc.id}>
          <button className="textLink barName" onClick={() => onOpen(doc.id)} title={doc.name}>{doc.name}</button>
          <div className="barTrack" aria-hidden="true"><div style={{width: `${100 * doc.chunk_count / maximum}%`}}/></div>
          <span className="barValue">{doc.chunk_count}</span>
        </div>)}</div> : <p className="muted">Нет данных</p>}
      </section>
    </>}
  </section>
}

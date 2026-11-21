import {corpusSummary, largestDocuments} from '../lib/data.js'

export default function OverviewPage({documents, corpora, corpusId, onCorpusChange, goTo, onOpen}) {
  const summary = corpusSummary(documents, corpusId)
  const top = largestDocuments(summary.list)
  const maximum = Math.max(1, ...top.map(doc => doc.chunk_count))
  return <section className="page">
    <div className="pageHeading">
      <div><span className="eyebrow">Состояние данных</span><h1>Обзор корпуса</h1><p className="muted">Сколько документов загружено, что уже индексировано и как распределён текст.</p></div>
      <label className="field compact">Корпус
        <select value={corpusId} onChange={event => onCorpusChange(Number(event.target.value))}>
          {corpora.map(corpus => <option key={corpus.id} value={corpus.id}>{corpus.name}</option>)}
        </select>
      </label>
    </div>
    <div className="statStrip" aria-label="Показатели выбранного корпуса">
      <div><span>Документов</span><strong>{summary.documents}</strong></div>
      <div><span>В индексе</span><strong>{summary.indexed}</strong></div>
      <div><span>Фрагментов</span><strong>{summary.chunks}</strong></div>
      <div><span>Готовность</span><strong>{summary.readyPercent}%</strong></div>
    </div>
    <div className="twoColumns">
      <section className="panel">
        <div className="sectionHead"><h2>Готовность индекса</h2><span className="muted">{summary.indexed} из {summary.documents}</span></div>
        <div className="progressTrack" role="progressbar" aria-label="Проиндексировано документов" aria-valuemin={0} aria-valuemax={100} aria-valuenow={summary.readyPercent}>
          <div className="progressFill" style={{width: `${summary.readyPercent}%`}} />
        </div>
        <div className="legend"><span><i className="dot indexed"/> Проиндексировано: {summary.indexed}</span><span><i className="dot waiting"/> Ожидает: {summary.pending}</span></div>
        <p className="muted">После загрузки новых файлов индекс нужно обновить.</p>
        <button className="plainLink" onClick={() => goTo('index')}>Перейти к индексации</button>
      </section>
      <section className="panel">
        <div className="sectionHead"><h2>Как работать</h2></div>
        <ol className="steps">
          <li><button className="plainLink" onClick={() => goTo('documents')}>Загрузить TXT</button><span>Каждый файл — отдельный документ.</span></li>
          <li><button className="plainLink" onClick={() => goTo('index')}>Построить индекс</button><span>Текст разбивается на фрагменты и векторы.</span></li>
          <li><button className="plainLink" onClick={() => goTo('search')}>Найти по смыслу</button><span>Можно сравнить результат с поиском по словам.</span></li>
        </ol>
      </section>
    </div>
    <section className="panel chartSection">
      <div className="sectionHead"><div><h2>Фрагменты по документам</h2><p className="muted">До восьми документов с наибольшим числом фрагментов.</p></div><span className="muted">{top.length ? `${top.length} показано` : 'Нет данных'}</span></div>
      {top.length ? <div className="barList" aria-label="Число фрагментов по документам">{top.map(doc =>
        <div className="barLine" key={doc.id}>
          <button className="textLink barName" onClick={() => onOpen(doc.id)} title={doc.name}>{doc.name}</button>
          <div className="barTrack" aria-hidden="true"><div style={{width: `${100 * doc.chunk_count / maximum}%`}} /></div>
          <span className="barValue">{doc.chunk_count}</span>
        </div>
      )}</div> : <p className="muted">Здесь появятся реальные показатели после индексации документов.</p>}
    </section>
  </section>
}

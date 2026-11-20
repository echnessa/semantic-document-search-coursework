import {useCallback, useEffect, useState} from 'react'

const sections = [['search', 'Поиск'], ['documents', 'Документы'], ['index', 'Индексация']]
const names = {pending: 'Не индексирован', indexed: 'В индексе', queued: 'В очереди', running: 'Выполняется', completed: 'Завершено', failed: 'Ошибка'}
const stages = {
  queued: 'Ожидание обработчика',
  preparing: 'Подготовка документа',
  loading_model: 'Загрузка модели (при первом запуске может занять несколько минут)',
  embedding: 'Векторизация документа',
  saving: 'Сохранение фрагментов',
  completed: 'Завершено',
  failed: 'Ошибка'
}
const emptyStatus = {documents: 0, indexed_documents: 0, chunks: 0}

async function api(path, options) {
  let response
  try { response = await fetch('/api' + path, options) }
  catch { throw new Error('Нет соединения с сервером. Проверьте, запущено ли приложение.') }
  const data = await response.json().catch(() => null)
  if (!response.ok) throw new Error(typeof data?.detail === 'string' ? data.detail : `Ошибка сервера (${response.status})`)
  return data
}
const send = (path, data) => api(path, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)})

function Results({data, onOpen}) {
  if (!data) return <p className="hint">Введите запрос и нажмите «Найти».</p>
  if (!data.results.length) return <p className="hint">Ничего не найдено. Проверьте запрос и состояние индекса.</p>
  return <ol className="resultList">{data.results.map(item =>
    <li key={item.document_id}>
      <div className="resultTitle"><button className="linkButton" onClick={() => onOpen(item.document_id)}>{item.title}</button><span className="score">{item.score.toFixed(4)}</span></div>
      <p>{item.fragment}</p>
    </li>
  )}</ol>
}

export default function App() {
  const [section, setSection] = useState('search')
  const [corpora, setCorpora] = useState([]), [corpusId, setCorpusId] = useState(1), [newCorpus, setNewCorpus] = useState('')
  const [documents, setDocuments] = useState([]), [status, setStatus] = useState(emptyStatus)
  const [query, setQuery] = useState(''), [mode, setMode] = useState('semantic'), [topK, setTopK] = useState(5)
  const [result, setResult] = useState(null), [opened, setOpened] = useState(null)
  const [error, setError] = useState(''), [notice, setNotice] = useState(''), [busy, setBusy] = useState(false)

  const refresh = useCallback(async () => {
    try {
      const [nextStatus, nextDocs, nextCorpora] = await Promise.all([api('/index/status'), api('/documents'), api('/corpora')])
      setStatus(nextStatus); setDocuments(nextDocs); setCorpora(nextCorpora)
    } catch (e) { setError(e.message) }
  }, [])

  useEffect(() => { refresh() }, [refresh])
  const running = ['queued', 'running'].includes(status.latest_job?.status)
  useEffect(() => {
    if (!running) return
    const interval = setInterval(refresh, 3000)
    return () => clearInterval(interval)
  }, [running, refresh])

  function begin() { setError(''); setNotice(''); setBusy(true) }
  async function upload(event) {
    const files = [...(event.target.files || [])]
    if (!files.length) return
    begin()
    try {
      const body = new FormData()
      files.forEach(file => body.append('files', file))
      const data = await api(`/documents/upload?corpus_id=${corpusId}`, {method: 'POST', body})
      setNotice(`Загружено: ${data.created.length}. Дубликатов: ${data.duplicates.length}.`)
      await refresh()
    } catch (e) { setError(e.message) }
    finally { setBusy(false); event.target.value = '' }
  }
  async function addCorpus(event) {
    event.preventDefault()
    if (!newCorpus.trim()) return
    begin()
    try {
      const item = await send('/corpora', {name: newCorpus.trim()})
      setCorpusId(item.id); setNewCorpus(''); setNotice('Корпус создан.'); await refresh()
    } catch (e) { setError(e.message) }
    finally { setBusy(false) }
  }
  async function remove(id) {
    if (!window.confirm('Удалить документ и связанные фрагменты?')) return
    begin()
    try { await api('/documents/' + id, {method: 'DELETE'}); setNotice('Документ удалён.'); await refresh() }
    catch (e) { setError(e.message) }
    finally { setBusy(false) }
  }
  async function index(kind) {
    begin()
    try { await api('/index/' + kind, {method: 'POST'}); setNotice('Задание поставлено в очередь.'); await refresh() }
    catch (e) { setError(e.message) }
    finally { setBusy(false) }
  }
  async function search(event) {
    event.preventDefault()
    if (!query.trim()) { setError('Введите поисковый запрос.'); return }
    begin(); setResult(null)
    try { setResult(await send('/search/' + mode, {query, top_k: topK, corpus_id: corpusId})) }
    catch (e) { setError(e.message) }
    finally { setBusy(false) }
  }
  async function openDocument(id) {
    try { setOpened(await api('/documents/' + id)) }
    catch (e) { setError(e.message) }
  }

  const corpusDocs = documents.filter(doc => doc.corpus_id === corpusId)
  return <div className="layout">
    <header className="siteHeader"><div className="headerInner"><strong>Поиск документов</strong><span>Локальная система семантического поиска</span></div></header>
    <main>
      <nav className="tabs" aria-label="Разделы">{sections.map(([id, label]) =>
        <button key={id} className={section === id ? 'selected' : ''} aria-current={section === id ? 'page' : undefined} onClick={() => setSection(id)}>{label}</button>
      )}</nav>
      <div className="summary">Документов: {status.documents} · В индексе: {status.indexed_documents} · Фрагментов: {status.chunks}</div>
      {error && <p className="message error" role="alert">{error} <button onClick={() => setError('')} aria-label="Закрыть ошибку">×</button></p>}
      {notice && <p className="message" role="status">{notice} <button onClick={() => setNotice('')} aria-label="Закрыть сообщение">×</button></p>}

      {section === 'search' && <section>
        <h1>Поиск</h1>
        <form onSubmit={search}>
          <label htmlFor="query">Поисковый запрос</label>
          <div className="searchLine"><input id="query" value={query} onChange={e => setQuery(e.target.value)} placeholder="Введите запрос на русском языке" maxLength={1000}/><button className="primary" disabled={busy}>Найти</button></div>
          <div className="formRow">
            <label>Режим <select value={mode} onChange={e => {setMode(e.target.value); setResult(null)}}><option value="semantic">По смыслу</option><option value="keyword">По словам</option><option value="compare">Сравнение</option></select></label>
            <label>Корпус <select value={corpusId} onChange={e => {setCorpusId(Number(e.target.value)); setResult(null)}}>{corpora.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
            <label>Результатов <select value={topK} onChange={e => setTopK(Number(e.target.value))}>{[3, 5, 10].map(k => <option key={k} value={k}>{k}</option>)}</select></label>
          </div>
        </form>
        <h2>Результаты</h2>
        {mode === 'compare' ? <div className="comparison"><div><h3>По смыслу</h3><Results data={result?.semantic} onOpen={openDocument}/></div><div><h3>По словам</h3><Results data={result?.keyword} onOpen={openDocument}/></div></div> : <Results data={result} onOpen={openDocument}/>}
        {result && <p className="hint">{mode === 'compare' ? 'Оценки методов имеют разные шкалы.' : `Время поиска: ${result.elapsed_ms} мс.`} Оценки не являются вероятностями релевантности.</p>}
      </section>}

      {section === 'documents' && <section>
        <h1>Документы</h1>
        <div className="formRow"><label>Корпус <select value={corpusId} onChange={e => setCorpusId(Number(e.target.value))}>{corpora.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label></div>
        <form className="inlineForm" onSubmit={addCorpus}><input aria-label="Название корпуса" placeholder="Название нового корпуса" value={newCorpus} maxLength={150} onChange={e => setNewCorpus(e.target.value)}/><button disabled={busy || !newCorpus.trim()}>Создать корпус</button></form>
        <div className="upload"><label htmlFor="files">Загрузить TXT-файлы (UTF-8, до 5 МБ каждый)</label><input id="files" type="file" accept=".txt,text/plain" multiple disabled={busy} onChange={upload}/></div>
        <div className="sectionHeading"><h2>Список документов ({corpusDocs.length})</h2><button onClick={refresh}>Обновить</button></div>
        {corpusDocs.length === 0 ? <p className="hint">В этом корпусе пока нет документов.</p> : <ul className="documents">{corpusDocs.map(doc => <li key={doc.id}><div><button className="linkButton" onClick={() => openDocument(doc.id)}>{doc.name}</button><small>{(doc.size_bytes / 1024).toFixed(1)} КБ · {doc.chunk_count} фрагментов · {names[doc.status] || doc.status}</small></div><button className="danger" disabled={busy} onClick={() => remove(doc.id)}>Удалить</button></li>)}</ul>}
      </section>}

      {section === 'index' && <section>
        <h1>Индексация</h1>
        <dl className="details"><dt>Модель</dt><dd>{status.model || '—'}</dd><dt>Размер фрагмента</dt><dd>{status.chunk_size ?? '—'} символов</dd><dt>Перекрытие</dt><dd>{status.chunk_overlap ?? '—'} символов</dd></dl>
        <div className="actions"><button className="primary" disabled={busy || running} onClick={() => index('build')}>Построить / обновить индекс</button><button disabled={busy || running} onClick={() => index('rebuild')}>Перестроить полностью</button></div>
        <h2>Последнее задание</h2>
        {status.latest_job ? <dl className="details"><dt>Номер</dt><dd>#{status.latest_job.id}</dd><dt>Статус</dt><dd>{names[status.latest_job.status] || status.latest_job.status}</dd><dt>Этап</dt><dd>{stages[status.latest_job.stats?.stage] || '—'}</dd><dt>Выполнено</dt><dd>{status.latest_job.stats?.documents ?? 0} из {status.latest_job.stats?.total_documents ?? '—'}</dd><dt>Документов</dt><dd>{status.latest_job.stats?.documents ?? 0}</dd><dt>Фрагментов</dt><dd>{status.latest_job.stats?.chunks ?? 0}</dd><dt>Время</dt><dd>{status.latest_job.stats?.duration_seconds ?? '—'} с</dd>{status.latest_job.error_message && <><dt>Ошибка</dt><dd>{status.latest_job.error_message}</dd></>}</dl> : <p className="hint">Индексация ещё не запускалась.</p>}
        {running && <p className="hint">Состояние обновляется автоматически каждые 3 секунды.</p>}
      </section>}
    </main>
    {opened && <div className="overlay" role="presentation" onClick={() => setOpened(null)}><article role="dialog" aria-modal="true" aria-label={opened.name} className="documentDialog" onClick={e => e.stopPropagation()}><header><h2>{opened.name}</h2><button onClick={() => setOpened(null)}>Закрыть</button></header><pre>{opened.content}</pre></article></div>}
  </div>
}

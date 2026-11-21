import {useState} from 'react'
import {api, post} from '../api.js'
import {corpusSummary} from '../lib/data.js'

export default function DocumentsPage({documents, corpora, corpusId, onCorpusChange, onRefresh, onOpen, onError, onNotice}) {
  const [newCorpus, setNewCorpus] = useState('')
  const [busy, setBusy] = useState(false)
  const list = corpusSummary(documents, corpusId).list
  const current = corpora.find(corpus => corpus.id === corpusId)

  async function perform(task) {
    setBusy(true)
    try { await task(); await onRefresh() }
    catch (error) { onError(error.message) }
    finally { setBusy(false) }
  }

  async function addCorpus(event) {
    event.preventDefault()
    if (!newCorpus.trim()) return
    await perform(async () => {
      const corpus = await post('/corpora', {name: newCorpus.trim()})
      onCorpusChange(corpus.id)
      setNewCorpus('')
    })
  }

  async function deleteCorpus() {
    if (!current || !window.confirm(`Удалить корпус «${current.name}» и все его документы (${list.length})?`)) return
    await perform(async () => {
      await api(`/corpora/${current.id}`, {method: 'DELETE'})
      onNotice(`Корпус «${current.name}» удалён`)
    })
  }

  async function upload(event) {
    const files = [...event.target.files]
    event.target.value = ''
    if (!files.length || !corpusId) return
    await perform(async () => {
      const form = new FormData()
      files.forEach(file => form.append('files', file))
      const result = await api(`/documents/upload?corpus_id=${corpusId}`, {method: 'POST', body: form})
      onNotice(`Загружено: ${result.created.length}, дубликатов: ${result.duplicates.length}`)
    })
  }

  async function replace(id, event) {
    const file = event.target.files[0]
    event.target.value = ''
    if (!file) return
    await perform(async () => {
      const form = new FormData()
      form.append('file', file)
      await api(`/documents/${id}`, {method: 'PUT', body: form})
      onNotice('Документ заменён')
    })
  }

  async function remove(id) {
    if (!window.confirm('Удалить документ?')) return
    await perform(() => api(`/documents/${id}`, {method: 'DELETE'}))
  }

  return <section className="page">
    <h1>Документы</h1>
    <div className="panel">
      <div className="formGrid">
        {corpora.length > 0 && <label className="field">Корпус
          <select value={corpusId ?? ''} onChange={event => onCorpusChange(Number(event.target.value))}>
            {corpora.map(corpus => <option key={corpus.id} value={corpus.id}>{corpus.name}</option>)}
          </select>
        </label>}
        <form className="inline" onSubmit={addCorpus}>
          <label className="field">Новый корпус<input value={newCorpus} onChange={event => setNewCorpus(event.target.value)} maxLength={150} placeholder="Название"/></label>
          <button disabled={busy || !newCorpus.trim()}>Создать</button>
        </form>
      </div>
      {current && <div className="corpusActions">
        <label className="field">Загрузить TXT <input type="file" multiple accept=".txt,text/plain" disabled={busy} onChange={upload}/></label>
        <button className="dangerLink" disabled={busy} onClick={deleteCorpus}>Удалить корпус</button>
      </div>}
      {!corpora.length && <p className="muted emptyNote">Создайте корпус, чтобы загрузить документы.</p>}
    </div>
    {current && <div className="panel">
      <div className="sectionHead"><h2>Документы</h2><span className="muted">{list.length}</span></div>
      {!list.length ? <p className="muted">Нет документов</p> : <div className="tableScroll"><table className="dataTable">
        <thead><tr><th>Название</th><th>Статус</th><th className="numeric">Фрагменты</th><th className="numeric">Размер</th><th>Действия</th></tr></thead>
        <tbody>{list.map(doc => <tr key={doc.id}>
          <td><button className="textLink" onClick={() => onOpen(doc.id)}>{doc.name}</button></td>
          <td>{doc.status === 'indexed' ? 'Готов' : 'Ожидает'}</td>
          <td className="numeric">{doc.chunk_count}</td>
          <td className="numeric">{(doc.size_bytes / 1024).toFixed(1)} КБ</td>
          <td><div className="cellActions">
            <label className={`fileAction ${busy ? 'disabled' : ''}`}>Заменить<input type="file" accept=".txt,text/plain" disabled={busy} onChange={event => replace(doc.id, event)}/></label>
            <button className="dangerLink" disabled={busy} onClick={() => remove(doc.id)}>Удалить</button>
          </div></td>
        </tr>)}</tbody>
      </table></div>}
    </div>}
  </section>
}

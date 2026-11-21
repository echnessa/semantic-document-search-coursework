import {useState} from 'react'
import {api, post} from '../api.js'
import {corpusSummary} from '../lib/data.js'

const labels = {pending: 'Ожидает индексации', indexed: 'В индексе'}

export default function DocumentsPage({documents, corpora, corpusId, onCorpusChange, onRefresh, onOpen, onError, onNotice}) {
  const [newCorpus, setNewCorpus] = useState('')
  const [busy, setBusy] = useState(false)
  const {list} = corpusSummary(documents, corpusId)

  async function perform(task) {
    setBusy(true)
    try { await task(); await onRefresh() }
    catch (error) { onError(error.message) }
    finally { setBusy(false) }
  }

  async function upload(event) {
    const files = [...event.target.files]
    event.target.value = ''
    if (!files.length) return
    await perform(async () => {
      const form = new FormData()
      for (const file of files) form.append('files', file)
      const result = await api(`/documents/upload?corpus_id=${corpusId}`, {method: 'POST', body: form})
      onNotice(`Добавлено: ${result.created.length}; уже существовали: ${result.duplicates.length}.`)
    })
  }

  async function replace(documentId, event) {
    const file = event.target.files[0]
    event.target.value = ''
    if (!file) return
    await perform(async () => {
      const form = new FormData()
      form.append('file', file)
      await api(`/documents/${documentId}`, {method: 'PUT', body: form})
      onNotice('Документ заменён. Обновите индекс для поиска по новому содержимому.')
    })
  }

  async function addCorpus(event) {
    event.preventDefault()
    if (!newCorpus.trim()) return
    await perform(async () => {
      const corpus = await post('/corpora', {name: newCorpus.trim()})
      onCorpusChange(corpus.id)
      setNewCorpus('')
      onNotice('Корпус создан.')
    })
  }

  async function remove(id) {
    if (!window.confirm('Удалить документ вместе с индексированными фрагментами?')) return
    await perform(async () => { await api(`/documents/${id}`, {method: 'DELETE'}); onNotice('Документ удалён.') })
  }

  return <section className="page">
    <div className="pageHeading"><div><span className="eyebrow">Исходные данные</span><h1>Документы</h1><p className="muted">Загрузка подготовленных TXT в UTF-8. Один файл — один документ.</p></div></div>
    <section className="panel">
      <div className="formGrid">
        <label className="field">Корпус
          <select value={corpusId} onChange={event => onCorpusChange(Number(event.target.value))}>
            {corpora.map(corpus => <option key={corpus.id} value={corpus.id}>{corpus.name}</option>)}
          </select>
        </label>
        <form className="inline" onSubmit={addCorpus}>
          <label className="field">Новый корпус<input placeholder="Название" value={newCorpus} maxLength={150} onChange={event => setNewCorpus(event.target.value)} /></label>
          <button disabled={busy || !newCorpus.trim()}>Создать</button>
        </form>
      </div>
      <div className="uploadLine"><label className="field" htmlFor="upload">Добавить файлы (можно несколько, до 5 МБ каждый)</label><input id="upload" type="file" accept=".txt,text/plain" multiple disabled={busy} onChange={upload}/></div>
    </section>
    <section className="panel">
      <div className="sectionHead"><h2>Список документов</h2><span className="muted">{list.length} шт.</span></div>
      {!list.length ? <p className="muted">Корпус пуст. Выберите файлы выше, затем постройте индекс.</p> :
        <div className="tableScroll"><table className="dataTable">
          <thead><tr><th>Название</th><th>Статус</th><th className="numeric">Фрагменты</th><th className="numeric">Размер</th><th>Действия</th></tr></thead>
          <tbody>{list.map(doc => <tr key={doc.id}>
            <td><button className="textLink" onClick={() => onOpen(doc.id)}>{doc.name}</button></td>
            <td><span className={`statusText ${doc.status === 'indexed' ? 'ok' : ''}`}>{labels[doc.status] || doc.status}</span></td>
            <td className="numeric">{doc.chunk_count}</td><td className="numeric">{(doc.size_bytes / 1024).toFixed(1)} КБ</td>
            <td><div className="cellActions">
              <label className={`fileAction ${busy ? 'disabled' : ''}`}>Заменить<input type="file" accept=".txt,text/plain" disabled={busy} onChange={event => replace(doc.id, event)} /></label>
              <button className="dangerLink" disabled={busy} onClick={() => remove(doc.id)}>Удалить</button>
            </div></td>
          </tr>)}</tbody>
        </table></div>}
    </section>
  </section>
}

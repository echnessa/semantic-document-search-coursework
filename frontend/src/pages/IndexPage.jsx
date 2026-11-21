import {useState} from 'react'
import {api} from '../api.js'
import {jobProgress} from '../lib/data.js'

const stageNames = {
  queued: 'В очереди', preparing: 'Подготовка', loading_model: 'Загрузка модели',
  embedding: 'Векторизация', saving: 'Сохранение', completed: 'Готово', failed: 'Ошибка',
}

export default function IndexPage({status, onRefresh, onError}) {
  const [busy, setBusy] = useState(false)
  const job = status.latest_job
  const running = ['queued', 'running'].includes(job?.status)
  const progress = jobProgress(job)

  async function start(kind) {
    setBusy(true)
    try { await api(`/index/${kind}`, {method: 'POST'}); await onRefresh() }
    catch (error) { onError(error.message) }
    finally { setBusy(false) }
  }

  return <section className="page">
    <h1>Индексация</h1>
    <div className="panel">
      <div className="actions">
        <button className="primary" disabled={busy || running || !status.documents} onClick={() => start('build')}>Обновить индекс</button>
        <button disabled={busy || running || !status.documents} onClick={() => start('rebuild')}>Перестроить</button>
      </div>
      {job && <>
        <div className="sectionHead"><strong>{stageNames[job.stats?.stage] || job.status}</strong><span>{job.stats?.documents ?? 0} / {job.stats?.total_documents ?? '—'}</span></div>
        <div className="progressTrack" role="progressbar" aria-label="Прогресс индексации" aria-valuenow={progress} aria-valuemin={0} aria-valuemax={100}>
          <div className="progressFill" style={{width: `${progress}%`}}/>
        </div>
        {job.error_message && <p className="errorText" role="alert">{job.error_message}</p>}
      </>}
    </div>
    <details className="detailsBox"><summary>Параметры</summary>
      <dl className="definition"><dt>Модель</dt><dd>{status.model}</dd><dt>Фрагмент</dt><dd>{status.chunk_size} символов</dd><dt>Перекрытие</dt><dd>{status.chunk_overlap} символов</dd><dt>В индексе</dt><dd>{status.indexed_documents} документов, {status.chunks} фрагментов</dd></dl>
    </details>
  </section>
}

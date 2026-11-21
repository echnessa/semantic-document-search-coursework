import {useState} from 'react'
import {api} from '../api.js'
import {jobProgress} from '../lib/data.js'

const stageNames = {
  queued: 'В очереди', preparing: 'Подготовка текста', loading_model: 'Загрузка модели',
  embedding: 'Создание векторов', saving: 'Сохранение фрагментов', completed: 'Готово', failed: 'Ошибка',
}
const statusNames = {queued: 'Ожидание', running: 'Выполняется', completed: 'Завершено', failed: 'Ошибка'}

export default function IndexPage({status, onRefresh, onError, onNotice}) {
  const [busy, setBusy] = useState(false)
  const job = status.latest_job
  const running = ['queued', 'running'].includes(job?.status)
  const progress = jobProgress(job)
  async function start(kind) {
    setBusy(true)
    try {
      await api(`/index/${kind}`, {method: 'POST'})
      onNotice('Индексация поставлена в очередь.')
      await onRefresh()
    } catch (error) { onError(error.message) }
    finally { setBusy(false) }
  }
  return <section className="page">
    <div className="pageHeading"><div><span className="eyebrow">Обработка данных</span><h1>Индексация</h1><p className="muted">Система разбивает текст на фрагменты и сохраняет их векторы для поиска.</p></div></div>
    <section className="panel">
      <h2>Действия</h2>
      <p className="muted">Индексация выполняется для всех корпусов. Загрузка модели при первом запуске может занять несколько минут.</p>
      <div className="actions"><button className="primary" disabled={busy || running || !status.documents} onClick={() => start('build')}>Обновить индекс</button><button disabled={busy || running || !status.documents} onClick={() => start('rebuild')}>Перестроить целиком</button></div>
      <p className="smallNote">«Обновить» обрабатывает только новые и изменённые документы; «Перестроить» — все заново.</p>
    </section>
    <section className="panel">
      <div className="sectionHead"><h2>Текущее задание</h2><button onClick={onRefresh}>Обновить статус</button></div>
      {job ? <>
        <p className="jobState"><strong>{statusNames[job.status] || job.status}</strong><span className="muted">Задание №{job.id}</span></p>
        <p className="muted">Этап: {stageNames[job.stats?.stage] || 'Подготовка'}{job.stats?.current_document ? ` · Документ №${job.stats.current_document}` : ''}</p>
        <div className="progressTrack" role="progressbar" aria-valuenow={progress} aria-valuemin={0} aria-valuemax={100} aria-label="Прогресс индексирования"><div className="progressFill" style={{width: `${progress}%`}}/></div>
        <p className="smallNote">Обработано документов: {job.stats?.documents ?? 0} из {job.stats?.total_documents ?? '—'} · Фрагментов в задании: {job.stats?.chunks ?? 0} · Время: {job.stats?.duration_seconds ?? '—'} с</p>
        {job.error_message && <p className="errorText" role="alert">{job.error_message}</p>}
        {running && <p className="muted">Статус обновляется автоматически. Можно перейти в другой раздел.</p>}
      </> : <p className="muted">Заданий ещё не было.</p>}
    </section>
    <details className="detailsBox"><summary>Параметры индексации</summary>
      <dl className="definition"><dt>Модель</dt><dd>{status.model || '—'}</dd><dt>Размер фрагмента</dt><dd>{status.chunk_size} символов</dd><dt>Перекрытие</dt><dd>{status.chunk_overlap} символов</dd><dt>Всего проиндексировано</dt><dd>{status.indexed_documents} документов, {status.chunks} фрагментов</dd></dl>
    </details>
  </section>
}

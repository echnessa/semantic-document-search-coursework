import {useCallback, useEffect, useState} from 'react'
import {api} from './api.js'
import DocumentDialog from './components/DocumentDialog.jsx'
import OverviewPage from './pages/OverviewPage.jsx'
import DocumentsPage from './pages/DocumentsPage.jsx'
import IndexPage from './pages/IndexPage.jsx'
import SearchPage from './pages/SearchPage.jsx'

const pages = [['overview', 'Обзор'], ['documents', 'Документы'], ['index', 'Индексация'], ['search', 'Поиск']]
const initialStatus = {documents: 0, indexed_documents: 0, chunks: 0}
function getPage() {
  const name = window.location.hash.replace(/^#\/?/, '')
  return pages.some(([key]) => key === name) ? name : 'overview'
}

export default function App() {
  const [page, setPage] = useState(getPage)
  const [documents, setDocuments] = useState([])
  const [corpora, setCorpora] = useState([{id: 1, name: 'Основной корпус'}])
  const [corpusId, setCorpusId] = useState(1)
  const [status, setStatus] = useState(initialStatus)
  const [opened, setOpened] = useState(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const refresh = useCallback(async () => {
    try {
      const [nextDocs, nextCorpora, nextStatus] = await Promise.all([api('/documents'), api('/corpora'), api('/index/status')])
      setDocuments(nextDocs)
      setCorpora(nextCorpora)
      setStatus(nextStatus)
      setCorpusId(previous => nextCorpora.some(c => c.id === previous) ? previous : nextCorpora[0]?.id ?? 1)
    } catch (exc) { setError(exc.message) }
  }, [])

  useEffect(() => {
    const onHashChange = () => setPage(getPage())
    window.addEventListener('hashchange', onHashChange)
    refresh()
    return () => window.removeEventListener('hashchange', onHashChange)
  }, [refresh])

  const running = ['queued', 'running'].includes(status.latest_job?.status)
  useEffect(() => {
    if (!running) return
    const interval = setInterval(refresh, 3000)
    return () => clearInterval(interval)
  }, [running, refresh])

  async function openDocument(id) {
    try { setOpened(await api(`/documents/${id}`)) }
    catch (exc) { setError(exc.message) }
  }
  function goTo(target) { window.location.hash = `/${target}`; setPage(target) }
  const shared = {corpora, corpusId, onCorpusChange: setCorpusId, onOpen: openDocument}
  const notifications = {onRefresh: refresh, onError: setError, onNotice: setNotice}

  return <div className="appShell">
    <header className="siteHeader"><div className="headerInner"><a className="brand" href="#/overview">Поиск документов</a><span className="productLabel">Семантический анализ текста</span></div></header>
    <div className="layout"><nav className="navigation" aria-label="Основные разделы">
      {pages.map(([key, label]) => <a key={key} href={`#/${key}`} className={page === key ? 'active' : ''} aria-current={page === key ? 'page' : undefined}>{label}</a>)}
    </nav>
      <main>
        {error && <div className="flash error" role="alert">{error}<button onClick={() => setError('')} aria-label="Закрыть ошибку">×</button></div>}
        {notice && <div className="flash" role="status">{notice}<button onClick={() => setNotice('')} aria-label="Закрыть сообщение">×</button></div>}
        {page === 'overview' && <OverviewPage documents={documents} {...shared} goTo={goTo}/>}
        {page === 'documents' && <DocumentsPage documents={documents} {...shared} {...notifications}/>}
        {page === 'index' && <IndexPage status={status} {...notifications}/>}
        {page === 'search' && <SearchPage documents={documents} {...shared} onError={setError}/>}
      </main>
    </div>
    <DocumentDialog document={opened} onClose={() => setOpened(null)}/>
  </div>
}

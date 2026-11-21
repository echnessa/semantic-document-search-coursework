import {useCallback, useEffect, useState} from 'react'
import {api} from './api.js'
import {selectedCorpus} from './lib/data.js'
import DocumentDialog from './components/DocumentDialog.jsx'
import OverviewPage from './pages/OverviewPage.jsx'
import DocumentsPage from './pages/DocumentsPage.jsx'
import IndexPage from './pages/IndexPage.jsx'
import SearchPage from './pages/SearchPage.jsx'

const pages = [['documents', 'Документы'], ['search', 'Поиск'], ['overview', 'Анализ'], ['index', 'Индексация']]
const initialStatus = {documents: 0, indexed_documents: 0, chunks: 0}
const getPage = () => pages.find(([key]) => key === window.location.hash.replace(/^#\/?/, ''))?.[0] ?? 'documents'

export default function App() {
  const [page, setPage] = useState(getPage)
  const [documents, setDocuments] = useState([])
  const [corpora, setCorpora] = useState([])
  const [corpusId, setCorpusId] = useState(null)
  const [status, setStatus] = useState(initialStatus)
  const [opened, setOpened] = useState(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const refresh = useCallback(async () => {
    try {
      const [nextDocs, nextCorpora, nextStatus] = await Promise.all([
        api('/documents'), api('/corpora'), api('/index/status'),
      ])
      setDocuments(nextDocs)
      setCorpora(nextCorpora)
      setStatus(nextStatus)
      setCorpusId(previous => selectedCorpus(previous, nextCorpora))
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

  const shared = {corpora, corpusId, onCorpusChange: setCorpusId, onOpen: openDocument}
  const notifications = {onRefresh: refresh, onError: setError, onNotice: setNotice}

  return <div className="appShell">
    <header className="siteHeader"><div className="headerInner"><a className="brand" href="#/documents">Поиск документов</a></div></header>
    <div className="layout">
      <nav className="navigation" aria-label="Разделы">{pages.map(([key, label]) =>
        <a key={key} href={`#/${key}`} className={page === key ? 'active' : ''}>{label}</a>
      )}</nav>
      <main>
        {error && <div className="flash error" role="alert">{error}<button onClick={() => setError('')} aria-label="Закрыть">×</button></div>}
        {notice && <div className="flash" role="status">{notice}<button onClick={() => setNotice('')} aria-label="Закрыть">×</button></div>}
        {page === 'documents' && <DocumentsPage documents={documents} {...shared} {...notifications}/>}
        {page === 'search' && <SearchPage documents={documents} {...shared} onError={setError}/>}
        {page === 'overview' && <OverviewPage documents={documents} {...shared}/>}
        {page === 'index' && <IndexPage status={status} {...notifications}/>}
      </main>
    </div>
    <DocumentDialog document={opened} onClose={() => setOpened(null)}/>
  </div>
}

export default function DocumentDialog({document, onClose}) {
  if (!document) return null
  return <div className="overlay" onClick={onClose} role="presentation">
    <article className="dialog" role="dialog" aria-modal="true" aria-label={document.name} onClick={event => event.stopPropagation()}>
      <header className="dialogHeader"><h2>{document.name}</h2><button onClick={onClose}>Закрыть</button></header>
      <pre className="documentText">{document.content}</pre>
    </article>
  </div>
}

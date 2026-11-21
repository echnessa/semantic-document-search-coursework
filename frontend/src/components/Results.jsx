export default function Results({data, onOpen}) {
  if (!data) return null
  if (!data.results.length) return <p className="muted">Ничего не найдено</p>
  return <ol className="results">{data.results.map(item => <li key={item.document_id}>
    <div className="resultHeading"><button className="textLink" onClick={() => onOpen(item.document_id)}>{item.title}</button>
      <span className="score" title="Оценка ранжирования">{item.score.toFixed(4)}</span></div>
    <p>{item.fragment}</p>
  </li>)}</ol>
}

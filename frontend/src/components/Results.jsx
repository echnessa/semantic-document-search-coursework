export default function Results({data, onOpen, emptyMessage = 'По этому запросу ничего не найдено.'}) {
  if (!data) return <p className="muted">Введите запрос, затем нажмите «Найти».</p>
  if (!data.results.length) return <p className="muted">{emptyMessage}</p>
  return <ol className="results">
    {data.results.map(item => <li key={item.document_id}>
      <div className="resultHeading">
        <button className="textLink" onClick={() => onOpen(item.document_id)}>{item.title}</button>
        <span className="score" title="Оценка ранжирования, не вероятность">{item.score.toFixed(4)}</span>
      </div>
      <p>{item.fragment}</p>
    </li>)}
  </ol>
}

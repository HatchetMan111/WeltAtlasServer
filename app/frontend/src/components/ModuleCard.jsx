export default function ModuleCard({
  title,
  note,
  status,
  errorText,
  staleText,
  children,
  className = '',
  id,
}) {
  const bad = status === 'error';
  const stale = status === 'stale';
  return (
    <section className={`card ${className}`} id={id}>
      <header className="card-head">
        <h2 className="card-title">{title}</h2>
        {note ? <p className="card-note">{note}</p> : null}
      </header>
      {stale && (
        <p className="card-flag card-flag-stale" role="status">
          {staleText}
        </p>
      )}
      {bad ? (
        <p className="card-flag card-flag-error" role="status">
          {errorText}
        </p>
      ) : (
        <div className="card-body">{children}</div>
      )}
    </section>
  );
}

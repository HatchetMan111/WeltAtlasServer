export function ErrorBox({ text, retryLabel, onRetry }) {
  return (
    <div className="state-box" role="alert">
      <p>{text}</p>
      {onRetry ? (
        <button type="button" className="btn-retry" onClick={onRetry}>
          {retryLabel}
        </button>
      ) : null}
    </div>
  );
}

export function ListSkeleton({ rows = 4 }) {
  return (
    <div className="skeleton-list" aria-hidden="true">
      {Array.from({ length: rows }).map((_, i) => (
        <div className="skeleton-row" key={i}>
          <span className="skeleton skeleton-chip" />
          <span className="skeleton skeleton-line" style={{ width: `${88 - (i % 3) * 16}%` }} />
        </div>
      ))}
    </div>
  );
}

export function PageLoading() {
  return (
    <div className="wrap page-loading" aria-busy="true" aria-label="Lade …">
      <div className="skeleton skeleton-hero" />
      <div className="skeleton-grid">
        <div className="skeleton skeleton-block" />
        <div className="skeleton skeleton-block" />
        <div className="skeleton skeleton-block" />
      </div>
    </div>
  );
}

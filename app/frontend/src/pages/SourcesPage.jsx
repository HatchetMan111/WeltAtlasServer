import { useEffect } from 'react';
import { Link } from 'react-router-dom';
import { useApp } from '../appContext.js';
import { useApi } from '../api.js';
import { t } from '../i18n.js';
import { fmtDateMedium } from '../format.js';
import { ErrorBox, PageLoading } from '../components/Feedback.jsx';

export default function SourcesPage() {
  const { lang } = useApp();
  const { data, loading, error, reload } = useApi(`/api/sources?lang=${lang}`);

  useEffect(() => {
    document.title = `${t(lang, 'sources_page_title')} – WeltAtlas`;
  }, [lang]);

  return (
    <div className="wrap page">
      <header className="page-head">
        <p className="eyebrow">WeltAtlas</p>
        <h1 className="page-title">{t(lang, 'sources_page_title')}</h1>
        <p className="page-lead">{t(lang, 'sources_page_lead')}</p>
        {data?.as_of ? (
          <p className="page-meta">{t(lang, 'sources_snapshot', { date: fmtDateMedium(lang, data.as_of) })}</p>
        ) : null}
      </header>

      {loading && <PageLoading />}
      {error && !loading && <ErrorBox text={t(lang, 'error_generic')} retryLabel={t(lang, 'retry')} onRetry={reload} />}

      {data?.sources && (
        <ul className="source-cards">
          {data.sources.map((s) => (
            <li className="card source-card" key={s.id}>
              <div className="source-card-head">
                <h2 className="card-title">{s.name}</h2>
                <span className="source-license">{s.license}</span>
              </div>
              <p className="source-purpose">{s.purpose_text}</p>
              <p className="source-attribution">{s.attribution}</p>
              <div className="source-links">
                <a href={s.url} target="_blank" rel="noopener noreferrer">
                  {s.url.replace(/^https?:\/\//, '').replace(/\/$/, '')} ↗
                </a>
                {s.license_url ? (
                  <a href={s.license_url} target="_blank" rel="noopener noreferrer">
                    {lang === 'de' ? 'Lizenz' : 'License'} ↗
                  </a>
                ) : null}
                {s.repo ? (
                  <a href={s.repo} target="_blank" rel="noopener noreferrer">
                    GitHub ↗
                  </a>
                ) : null}
              </div>
            </li>
          ))}
        </ul>
      )}

      <p className="page-back">
        <Link to={`/${lang}/`} className="text-link">
          ← {t(lang, 'to_home')}
        </Link>
      </p>
    </div>
  );
}

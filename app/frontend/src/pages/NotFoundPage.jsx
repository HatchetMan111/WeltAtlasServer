import { Link } from 'react-router-dom';
import { useApp } from '../appContext.js';
import { t } from '../i18n.js';

export default function NotFoundPage() {
  const { lang } = useApp();
  return (
    <div className="wrap page">
      <div className="state-box state-box-lg">
        <h1>{t(lang, 'page_not_found_title')}</h1>
        <p>{t(lang, 'error_not_found')}</p>
        <Link className="btn-retry" to={`/${lang}/`}>
          {t(lang, 'to_home')}
        </Link>
      </div>
    </div>
  );
}

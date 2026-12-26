import { useEffect } from 'react';
import { Link } from 'react-router-dom';
import { useApp } from '../appContext.js';
import { t } from '../i18n.js';

export default function AboutPage() {
  const { lang } = useApp();

  useEffect(() => {
    document.title = `${t(lang, 'about_page_title')} – WeltAtlas`;
  }, [lang]);

  return (
    <div className="wrap page">
      <header className="page-head">
        <p className="eyebrow">WeltAtlas</p>
        <h1 className="page-title">{t(lang, 'about_page_title')}</h1>
      </header>

      <div className="prose card">
        <p>{t(lang, 'about_p1')}</p>
        <p>{t(lang, 'about_p2')}</p>
        <p>{t(lang, 'about_p3')}</p>
        <p>{t(lang, 'about_p4')}</p>
        <p>{t(lang, 'about_p5')}</p>
        <h2>{t(lang, 'about_tech_title')}</h2>
        <p className="prose-tech">{t(lang, 'about_tech')}</p>
        <p className="prose-links">
          <Link to={`/${lang}/sources`} className="text-link">
            {t(lang, 'sources_link')} →
          </Link>
        </p>
      </div>

      <p className="page-back">
        <Link to={`/${lang}/`} className="text-link">
          ← {t(lang, 'to_home')}
        </Link>
      </p>
    </div>
  );
}

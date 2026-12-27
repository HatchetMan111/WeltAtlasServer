import { Link, useLocation, useNavigate } from 'react-router-dom';
import { t } from '../i18n.js';
import { useApp } from '../appContext.js';
import InstallButton from './InstallButton.jsx';

function LogoMark() {
  return (
    <svg className="logo-mark" width="26" height="26" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" strokeWidth="1.6" />
      <ellipse cx="12" cy="12" rx="4" ry="9" fill="none" stroke="currentColor" strokeWidth="1.15" opacity="0.75" />
      <line x1="3" y1="12" x2="21" y2="12" stroke="currentColor" strokeWidth="1.15" opacity="0.75" />
      <path d="M5.2 7.4h13.6M5.2 16.6h13.6" stroke="currentColor" strokeWidth="1" opacity="0.45" />
      <circle cx="15.9" cy="8.1" r="1.9" fill="#ffb15c" />
    </svg>
  );
}

export default function Header() {
  const { lang } = useApp();
  const location = useLocation();
  const navigate = useNavigate();
  const path = location.pathname;
  const base = `/${lang}`;
  const isWorld = path === base || path === `${base}/` || path.startsWith(`${base}/country/`);
  const isCities = path.startsWith(`${base}/cities`);
  const isCompare = path.startsWith(`${base}/compare`);
  const isSources = path === `${base}/sources`;
  const isAbout = path === `${base}/about`;

  function switchTo(other) {
    if (other === lang) return;
    const rest = path.replace(/^\/(de|en|ru)(?=\/|$)/, '');
    navigate(`/${other}${rest || '/'}${location.search || ''}${location.hash || ''}`);
  }

  return (
    <header className="site-header">
      <div className="header-inner">
        <Link to={`${base}/`} className="brand" aria-label="WeltAtlas – Startseite">
          <LogoMark />
          <span className="brand-word">{t(lang, 'brand')}</span>
        </Link>

        <nav className="main-nav" aria-label="Navigation">
          <Link
            to={`${base}/`}
            className={`nav-link${isWorld ? ' is-active' : ''}`}
            aria-current={isWorld ? 'page' : undefined}
          >
            {t(lang, 'nav_world')}
          </Link>
          <Link
            to={`${base}/cities`}
            className={`nav-link${isCities ? ' is-active' : ''}`}
            aria-current={isCities ? 'page' : undefined}
          >
            {t(lang, 'nav_cities')}
          </Link>
          <Link
            to={`${base}/compare`}
            className={`nav-link${isCompare ? ' is-active' : ''}`}
            aria-current={isCompare ? 'page' : undefined}
          >
            {t(lang, 'nav_compare')}
          </Link>
          <Link
            to={`${base}/sources`}
            className={`nav-link${isSources ? ' is-active' : ''}`}
            aria-current={isSources ? 'page' : undefined}
          >
            {t(lang, 'nav_sources')}
          </Link>
          <Link
            to={`${base}/about`}
            className={`nav-link${isAbout ? ' is-active' : ''}`}
            aria-current={isAbout ? 'page' : undefined}
          >
            {t(lang, 'nav_about')}
          </Link>
        </nav>

        <div className="header-tools">
          <InstallButton />
          <div className="lang-toggle" role="group" aria-label={t(lang, 'switch_lang')}>
            {['de', 'en', 'ru'].map((code) => (
              <button
                key={code}
                type="button"
                className={lang === code ? 'is-active' : ''}
                aria-pressed={lang === code}
                title={t(lang, `lang_${code}`)}
                onClick={() => switchTo(code)}
              >
                {code.toUpperCase()}
              </button>
            ))}
          </div>
        </div>
      </div>
    </header>
  );
}

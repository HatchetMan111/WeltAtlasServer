import { Link } from 'react-router-dom';
import { t } from '../i18n.js';
import { useApp } from '../appContext.js';

export default function Footer() {
  const { lang } = useApp();
  return (
    <footer className="site-footer">
      <div className="footer-inner">
        <p className="footer-note">{t(lang, 'footer_note')}</p>
        <nav className="footer-links" aria-label="Footer">
          <Link to={`/${lang}/sources`}>{t(lang, 'nav_sources')}</Link>
          <Link to={`/${lang}/about`}>{t(lang, 'nav_about')}</Link>
          <a href="https://www.naturalearthdata.com/" target="_blank" rel="noopener noreferrer">
            Natural Earth
          </a>
          <a href="https://restcountries.com/" target="_blank" rel="noopener noreferrer">
            REST Countries
          </a>
        </nav>
        <p className="footer-credit">{t(lang, 'footer_map_credit')}</p>
      </div>
    </footer>
  );
}

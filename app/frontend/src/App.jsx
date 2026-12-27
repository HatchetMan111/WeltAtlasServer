import { useEffect, useMemo } from 'react';
import { Navigate, Outlet, Route, Routes, useLocation, useParams } from 'react-router-dom';
import { AppCtx } from './appContext.js';
import { useApi, useOnline } from './api.js';
import { t } from './i18n.js';
import Header from './components/Header.jsx';
import Footer from './components/Footer.jsx';
import HomePage from './pages/HomePage.jsx';
import CountryPage from './pages/CountryPage.jsx';
import ComparePage from './pages/ComparePage.jsx';
import CitiesPage from './pages/CitiesPage.jsx';
import SourcesPage from './pages/SourcesPage.jsx';
import AboutPage from './pages/AboutPage.jsx';
import NotFoundPage from './pages/NotFoundPage.jsx';

const LANGS = ['de', 'en', 'ru'];

function RootRedirect() {
  let target = 'de';
  try {
    const pref = (navigator.languages && navigator.languages[0]) || navigator.language || 'de';
    const low = pref.toLowerCase();
    if (low.startsWith('ru')) target = 'ru';
    else if (low.startsWith('en')) target = 'en';
  } catch {
    target = 'de';
  }
  return <Navigate to={`/${target}/`} replace />;
}

function LangRoute() {
  const { lang } = useParams();
  if (!LANGS.includes(lang)) return <Navigate to="/de/" replace />;
  return <LangLayout lang={lang} />;
}

function LangLayout({ lang }) {
  const { data: countriesData } = useApi(`/api/countries?lang=${lang}`);
  const countries = useMemo(() => countriesData?.countries || [], [countriesData]);
  const countryIds = useMemo(() => new Set(countries.map((c) => c.id)), [countries]);
  const online = useOnline();
  const location = useLocation();

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  useEffect(() => {
    window.scrollTo(0, 0);
  }, [location.pathname]);

  useEffect(() => {
    document.title = `WeltAtlas – ${t(lang, 'tagline')}`;
  }, [lang]);

  return (
    <AppCtx.Provider value={{ lang, countries, countryIds, online }}>
      <div className="app">
        <a className="skip-link" href="#main">
          {t(lang, 'skip_link')}
        </a>
        <Header />
        {!online && (
          <div className="offline-banner" role="status">
            {t(lang, 'offline_banner')}
          </div>
        )}
        <main id="main">
          <Outlet />
        </main>
        <Footer />
      </div>
    </AppCtx.Provider>
  );
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<RootRedirect />} />
      <Route path="/:lang" element={<LangRoute />}>
        <Route index element={<HomePage />} />
        <Route path="country/:code" element={<CountryPage />} />
        <Route path="compare" element={<ComparePage />} />
        <Route path="compare/:pair" element={<ComparePage />} />
        <Route path="cities" element={<CitiesPage />} />
        <Route path="sources" element={<SourcesPage />} />
        <Route path="about" element={<AboutPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/de/" replace />} />
    </Routes>
  );
}

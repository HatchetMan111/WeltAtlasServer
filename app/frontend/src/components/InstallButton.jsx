import { useEffect, useState } from 'react';
import { t } from '../i18n.js';
import { useApp } from '../appContext.js';

export default function InstallButton() {
  const { lang } = useApp();
  // main.jsx merkt sich das Event schon beim Laden der Seite (vor dem Render).
  const [promptEvent, setPromptEvent] = useState(() => window.__weltatlasInstallPrompt || null);

  useEffect(() => {
    const sync = () => setPromptEvent(window.__weltatlasInstallPrompt || null);
    window.addEventListener('weltatlas:install-available', sync);
    return () => window.removeEventListener('weltatlas:install-available', sync);
  }, []);

  if (!promptEvent) return null;

  async function install() {
    try {
      promptEvent.prompt();
      await promptEvent.userChoice;
    } catch {
      /* Nutzer hat abgebrochen */
    }
    window.__weltatlasInstallPrompt = null;
    setPromptEvent(null);
  }

  return (
    <button type="button" className="btn-install" onClick={install}>
      {t(lang, 'install_app')}
    </button>
  );
}

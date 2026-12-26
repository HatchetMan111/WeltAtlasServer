import { useEffect, useState } from 'react';
import { t } from '../i18n.js';
import { useApp } from '../appContext.js';

export default function InstallButton() {
  const { lang } = useApp();
  const [promptEvent, setPromptEvent] = useState(null);

  useEffect(() => {
    const onPrompt = (event) => {
      event.preventDefault();
      setPromptEvent(event);
    };
    const onInstalled = () => setPromptEvent(null);
    window.addEventListener('beforeinstallprompt', onPrompt);
    window.addEventListener('appinstalled', onInstalled);
    return () => {
      window.removeEventListener('beforeinstallprompt', onPrompt);
      window.removeEventListener('appinstalled', onInstalled);
    };
  }, []);

  if (!promptEvent) return null;

  async function install() {
    try {
      promptEvent.prompt();
      await promptEvent.userChoice;
    } catch {
      /* Nutzer hat abgebrochen */
    }
    setPromptEvent(null);
  }

  return (
    <button type="button" className="btn-install" onClick={install}>
      {t(lang, 'install_app')}
    </button>
  );
}

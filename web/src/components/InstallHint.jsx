import { useEffect, useState } from 'react';
import { useStored } from '../storage.js';
import Icon from './Icon.jsx';

const standalone = () => window.matchMedia('(display-mode: standalone)').matches || window.navigator.standalone === true;
const isIOS = /iphone|ipad|ipod/i.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);

/** Shown only when installing is possible: the browser's own prompt, or iPhone instructions. */
export default function InstallHint() {
  const [dismissed, setDismissed] = useStored('install', false);
  const [prompt, setPrompt] = useState(null);
  useEffect(() => {
    const onPrompt = (e) => { e.preventDefault(); setPrompt(e); };
    const onInstalled = () => setPrompt(null);
    window.addEventListener('beforeinstallprompt', onPrompt);
    window.addEventListener('appinstalled', onInstalled);
    return () => {
      window.removeEventListener('beforeinstallprompt', onPrompt);
      window.removeEventListener('appinstalled', onInstalled);
    };
  }, []);
  if (dismissed || standalone() || !(prompt || isIOS)) return null;
  return (
    <div className="install">
      <p><strong>Get the app.</strong> {prompt ? 'Opens from your home screen.' : 'In Safari tap Share, then “Add to Home Screen”.'}</p>
      {prompt && <button className="btn small" onClick={async () => { prompt.prompt(); await prompt.userChoice.catch(() => null); setPrompt(null); }}>Install</button>}
      <button className="icon-btn" onClick={() => setDismissed(true)} aria-label="Dismiss"><Icon name="close" size={18} /></button>
    </div>
  );
}

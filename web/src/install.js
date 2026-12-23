// Installing the app. Chrome hands over its install prompt once; when it's used up (or on iPhone, Firefox,
// or inside Telegram's browser) we show the manual steps instead, so there is always a way to install.
import { useEffect, useState } from 'react';
import { useStored } from './storage.js';

let caught = null;                                    // the event can arrive before React has started
window.addEventListener('beforeinstallprompt', (e) => { e.preventDefault(); caught = e; });

const ua = navigator.userAgent;
export const platform = /iphone|ipad|ipod/i.test(ua) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)
  ? 'iphone' : /android/i.test(ua) ? 'android' : 'computer';
export const isStandalone = () => window.matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;

export function useInstall({ toast, showSteps }) {
  const [prompt, setPrompt] = useState(caught);
  const [installed, setInstalled] = useStored('installed', false);
  const [bannerClosed, setBannerClosed] = useStored('install', false);
  useEffect(() => {
    const onPrompt = (e) => { setPrompt(e); setInstalled(false); };      // Chrome only offers this when it isn't installed
    const onInstalled = () => { setPrompt(null); setInstalled(true); };
    if (caught) onPrompt(caught);
    window.addEventListener('beforeinstallprompt', onPrompt);
    window.addEventListener('appinstalled', onInstalled);
    return () => {
      window.removeEventListener('beforeinstallprompt', onPrompt);
      window.removeEventListener('appinstalled', onInstalled);
    };
  }, [setInstalled]);

  const install = async () => {
    if (!prompt) { showSteps(); return; }
    setPrompt(null);
    caught = null;
    try {
      await prompt.prompt();
      const { outcome } = await prompt.userChoice;
      toast(outcome === 'accepted'
        ? 'Installing. Look for ECE Jobs in your apps in about a minute.'
        : 'Not installed. You can still do it later from the Install button.');
    } catch { showSteps(); }
  };
  const inApp = isStandalone();
  return {
    install, inApp, installed,
    banner: !inApp && !installed && !bannerClosed, closeBanner: () => setBannerClosed(true),
    button: !inApp && !installed && bannerClosed,
  };
}

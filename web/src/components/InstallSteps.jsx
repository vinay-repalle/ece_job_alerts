import { platform } from '../install.js';
import Sheet from './Sheet.jsx';

const STEPS = {
  android: ['Android phone', [
    'Open this page in Chrome. If you came from Telegram, tap ⋮ and choose “Open in Chrome” first.',
    'Tap ⋮ at the top right of Chrome.',
    'Tap “Add to Home screen”, then “Install”.',
    'Wait about a minute, then look for ECE Jobs in your list of apps.',
  ]],
  iphone: ['iPhone', [
    'Open this page in Safari.',
    'Tap the Share button.',
    'Scroll down and tap “Add to Home Screen”, then “Add”.',
  ]],
  computer: ['Computer', [
    'Open this page in Chrome or Edge.',
    'Click the install icon at the right end of the address bar.',
    'Click “Install”.',
  ]],
};

const Steps = ({ id }) => <ol className="steps">{STEPS[id][1].map((s) => <li key={s}>{s}</li>)}</ol>;

export default function InstallSteps({ onClose, toast }) {
  return (
    <Sheet title="Install the app" onClose={onClose} toast={toast}>
      <h4>{STEPS[platform][0]}</h4>
      <Steps id={platform} />
      {platform === 'android' && (
        <section>
          <h4>Installed, but can’t see it?</h4>
          <ul className="bullets">
            <li>Search “ECE Jobs” in your list of apps. Many phones don’t put new apps on the home screen.</li>
            <li>On Redmi, Realme, Oppo and Vivo phones, open Settings, Apps, Chrome, Permissions, and allow “Home screen shortcuts”. Then install again.</li>
          </ul>
        </section>
      )}
      <section>
        {Object.keys(STEPS).filter((id) => id !== platform).map((id) => (
          <details key={id}><summary>{STEPS[id][0]}</summary><Steps id={id} /></details>
        ))}
      </section>
    </Sheet>
  );
}

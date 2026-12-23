import { useState } from 'react';

const FIELDS = [
  ['name', 'Full name', '', { autoComplete: 'name' }],
  ['email', 'Email', '', { type: 'email', autoComplete: 'email' }],
  ['phone', 'Phone', '', { type: 'tel', autoComplete: 'tel' }],
  ['college', 'College / university', ''],
  ['degree', 'Degree, branch and year', 'B.Tech ECE, 2026'],
  ['cgpa', 'CGPA / percentage', '8.0 / 10'],
  ['school', '12th and 10th marks', '12th: 9.0, 10th: 9.5'],
  ['experience', 'Experience', 'Fresher, 6 months internship'],
  ['location', 'Current location', 'Bangalore'],
  ['preferred', 'Preferred locations', 'Bangalore, Hyderabad'],
  ['notice', 'Notice period', 'Can join immediately'],
  ['ectc', 'Expected salary', 'As per company standards'],
  ['linkedin', 'LinkedIn link', 'https://www.linkedin.com/in/…', { type: 'url' }],
  ['resume', 'Resume link', 'https://drive.google.com/…', { type: 'url' }],
  ['skills', 'Key skills', '', { multi: true }],
  ['project', 'Main project (2–3 lines)', '', { multi: true }],
  ['summary', 'About me (2–3 lines)', 'A short intro for “Tell us about yourself”', { multi: true }],
  ['why', 'Why do you want this role?', '', { multi: true }],
];

function Field({ id, label, onLabel, placeholder, multi, value, onChange, onCopy, onDelete, ...input }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    if (await onCopy(value)) { setCopied(true); setTimeout(() => setCopied(false), 1400); }
  };
  const props = { id: `f-${id}`, value, placeholder, onChange: (e) => onChange(e.target.value) };
  return (
    <div className={multi ? 'field multi' : 'field'}>
      <div className="field-head">
        {onLabel
          ? <input className="field-name" value={label} onChange={(e) => onLabel(e.target.value)} placeholder="Your question" aria-label="Question" />
          : <label htmlFor={`f-${id}`}>{label}</label>}
        {onDelete && <button className="link quiet" onClick={onDelete}>Delete</button>}
        <button className="link" onClick={copy} disabled={!value.trim()}>{copied ? 'Copied' : 'Copy'}</button>
      </div>
      {multi ? <textarea rows={3} aria-label={label || 'Answer'} {...props} /> : <input {...input} {...props} />}
    </div>
  );
}

export default function MyDetails({ profile, setProfile, onCopy, onBackup, onRestore, toast, install, onSteps }) {
  const values = profile.values || {};
  const custom = profile.custom || [];
  const update = (patch) => setProfile((p) => ({ ...p, ...patch(p), saved_at: Date.now() }));
  const setValue = (id, v) => update((p) => ({ values: { ...p.values, [id]: v } }));
  const add = () => update((p) => ({ custom: [...(p.custom || []), { id: `c${Date.now().toString(36)}`, label: '' }] }));
  const del = (c) => {
    const before = profile;
    update((p) => ({ custom: p.custom.filter((x) => x.id !== c.id), values: { ...p.values, [c.id]: '' } }));
    toast('Question deleted', 'Undo', () => setProfile(before));
  };
  return (
    <div className="details">
      <h2>My details</h2>
      <p className="muted">Answers that job forms keep asking for. Fill them in once, then copy and paste while applying. They stay on this device.</p>
      <div className="fields">
        {FIELDS.map(([id, label, placeholder, extra]) => (
          <Field key={id} id={id} label={label} placeholder={placeholder} value={values[id] || ''} onChange={(v) => setValue(id, v)} onCopy={onCopy} {...extra} />
        ))}
        {custom.map((c) => (
          <Field key={c.id} id={c.id} label={c.label} multi value={values[c.id] || ''} onCopy={onCopy} onDelete={() => del(c)}
            onLabel={(label) => update((p) => ({ custom: p.custom.map((x) => (x.id === c.id ? { ...x, label } : x)) }))} onChange={(v) => setValue(c.id, v)} />
        ))}
      </div>
      <button className="btn" onClick={add}>Add your own question</button>

      {!install.inApp && (
        <>
          <h2>Install the app</h2>
          <p className="muted">{install.installed ? 'ECE Jobs is installed on this device. Open it from your list of apps.' : 'Add ECE Jobs to your phone and open it like any other app.'}</p>
          <div className="row">
            {!install.installed && <button className="btn primary" onClick={install.install}>Install</button>}
            <button className="btn" onClick={onSteps}>{install.installed ? 'I can’t find it' : 'Show me the steps'}</button>
          </div>
        </>
      )}

      <h2>Backup</h2>
      <p className="muted">Saved jobs, notes and details are only on this device. Keep a backup before you change phones.</p>
      <div className="row">
        <button className="btn" onClick={onBackup}>Download backup</button>
        <label className="btn">Restore backup<input type="file" accept="application/json" className="sr-only" onChange={onRestore} /></label>
      </div>
    </div>
  );
}

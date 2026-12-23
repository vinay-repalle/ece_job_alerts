import { useState } from 'react';
import { CHOICES, CITIES } from '../jobs.js';

function Group({ title, children }) {
  return <fieldset className="group"><legend>{title}</legend>{children}</fieldset>;
}

function Segments({ name, value, counts, onChange }) {
  return (
    <div className="options">
      {CHOICES[name].map(([v, label]) => (
        <button key={v} className="option" aria-pressed={value === v} onClick={() => onChange({ [name]: v })}
          disabled={!counts[v] && value !== v}>
          {label}{v !== 'any' && <span className="n">{counts[v] || 0}</span>}
        </button>
      ))}
    </div>
  );
}

function Checks({ name, values, options, counts, onChange }) {
  const toggle = (v) => onChange({ [name]: values.includes(v) ? values.filter((x) => x !== v) : [...values, v] });
  return (
    <div className="checks">
      {options.map((v) => (
        <label key={v} className={counts[v] || values.includes(v) ? '' : 'off'}>
          <input type="checkbox" checked={values.includes(v)} disabled={!counts[v] && !values.includes(v)} onChange={() => toggle(v)} />
          <span>{v}</span><span className="n">{counts[v] || 0}</span>
        </label>
      ))}
    </div>
  );
}

function Companies({ filters, counts, onChange }) {
  const [all, setAll] = useState(false);
  const names = [...new Set([...filters.companies, ...Object.keys(counts)])]
    .sort((a, b) => (counts[b] || 0) - (counts[a] || 0) || a.localeCompare(b));
  const shown = all ? names : names.filter((n, i) => i < 5 || filters.companies.includes(n));
  return (
    <>
      <Checks name="companies" values={filters.companies} options={shown} counts={counts} onChange={onChange} />
      {names.length > 5 && <button className="link" onClick={() => setAll(!all)}>{all ? 'Show fewer' : `Show all ${names.length}`}</button>}
    </>
  );
}

export default function Filters({ filters, counts, onChange, roleLabel, onHelp }) {
  const flag = (key, label) => (
    <label><input type="checkbox" checked={filters[key]} onChange={(e) => onChange({ [key]: e.target.checked })} /><span>{label}</span></label>
  );
  return (
    <div className="filters">
      <Group title="Job type"><Segments name="tier" value={filters.tier} counts={counts.tier} onChange={onChange} />
        <p className="hint"><b>Exact role</b>: {roleLabel} jobs. <b>Related ECE</b>: other jobs ECE freshers can apply for. <button className="link" onClick={onHelp}>What the labels mean</button></p>
      </Group>
      <Group title="Experience"><Segments name="exp" value={filters.exp} counts={counts.exp} onChange={onChange} /></Group>
      <Group title="City"><Checks name="cities" values={filters.cities} options={CITIES} counts={counts.cities} onChange={onChange} /></Group>
      <Group title="Company"><Companies filters={filters} counts={counts.companies} onChange={onChange} /></Group>
      <Group title="Date found"><Segments name="added" value={filters.added} counts={counts.added} onChange={onChange} /></Group>
      <Group title="Source"><Segments name="source" value={filters.source} counts={counts.source} onChange={onChange} /></Group>
      <Group title="Work mode"><Checks name="modes" values={filters.modes} options={CHOICES.modes.map(([v]) => v)} counts={counts.modes} onChange={onChange} /></Group>
      <Group title="More">
        <div className="checks">
          {flag('goodOnly', 'Only good matches')}
          {flag('hideShift', 'Hide night-shift jobs')}
          {flag('showHidden', 'Show jobs I hid')}
        </div>
      </Group>
    </div>
  );
}

import { useCallback, useDeferredValue, useEffect, useMemo, useRef, useState } from 'react';
import { downloadBackup, mergeProfile, mergeTracker } from './backup.js';
import Filters from './components/Filters.jsx';
import Help from './components/Help.jsx';
import Icon from './components/Icon.jsx';
import InstallSteps from './components/InstallSteps.jsx';
import JobDetail from './components/JobDetail.jsx';
import JobRow from './components/JobRow.jsx';
import MyDetails from './components/MyDetails.jsx';
import Sheet from './components/Sheet.jsx';
import {
  DEFAULT_FILTERS, activeFilters, countOptions, expLabel, isApplied, isDue, matchesText, passes, plural, safeUrl, sections, shortDate,
} from './jobs.js';
import { useInstall } from './install.js';
import { useStored } from './storage.js';

const TABS = [['jobs', 'Jobs'], ['saved', 'Saved'], ['applied', 'Applied'], ['details', 'My details']];
const startParams = new URLSearchParams(window.location.search);

async function copyText(text) {
  try { await navigator.clipboard.writeText(text); return true; } catch { return false; }
}

export default function App() {
  const [data, setData] = useState(null);
  const [status, setStatusText] = useState('loading');           // loading | ready | offline
  const [busy, setBusy] = useState(false);
  const [tab, setTab] = useState(() => (TABS.some(([id]) => id === startParams.get('tab')) ? startParams.get('tab') : 'jobs'));
  const [typed, setQuery] = useState('');
  const query = useDeferredValue(typed.trim());
  const [filters, setFilters] = useStored('filters', (saved) => ({
    ...DEFAULT_FILTERS, ...saved, ...(startParams.get('role') ? { role: startParams.get('role') } : {}),   // Telegram links: ?role=pd
  }));
  const [tracker, setTracker] = useStored('tracker', {});
  const [profile, setProfile] = useStored('profile', { values: {}, custom: [], saved_at: 0 });
  const [overlay, setOverlay] = useState(null);                  // null | {type: 'filters'} | {type: 'job', job}
  const [note, setNote] = useState(null);                        // the toast: {msg, label, action}
  const noteTimer = useRef();
  const loadedAt = useRef(0);
  const pendingApply = useRef(null);

  const toast = useCallback((msg, label, action) => {
    clearTimeout(noteTimer.current);
    setNote({ msg, label, action });
    noteTimer.current = setTimeout(() => setNote(null), label ? 7000 : 2600);
  }, []);

  /* ---------- data ---------- */
  const load = useCallback(async () => {
    try {
      const res = await fetch('./data/jobs.json', { cache: 'no-cache' });
      if (!res.ok) throw new Error(String(res.status));
      const next = await res.json();
      setData(next);
      setStatusText('ready');
      loadedAt.current = Date.now();
      return next;
    } catch {
      setStatusText((s) => (s === 'ready' ? s : 'offline'));
      return null;
    }
  }, []);
  useEffect(() => {
    if (window.location.search) window.history.replaceState(null, '', window.location.pathname);
    load();
  }, [load]);

  const refresh = async () => {
    setBusy(true);
    const before = data?.updated_at;
    const [next] = await Promise.all([load(), new Promise((r) => setTimeout(r, 400))]);
    setBusy(false);
    toast(!next ? 'No connection. Showing your last list.' : next.updated_at !== before ? 'New jobs loaded' : 'You’re up to date');
  };

  const jobs = data?.jobs ?? [];
  const roles = data?.roles ?? [];
  const role = roles.some((r) => r.id === filters.role) ? filters.role : 'all';
  const f = useMemo(() => ({ ...filters, role }), [filters, role]);
  const roleName = (id) => roles.find((r) => r.id === id)?.label ?? id;
  const roleSkills = (id) => roles.find((r) => r.id === id)?.skills ?? [];
  const latest = data?.run?.date ?? '';

  /* ---------- sheets: the phone's Back button closes them ---------- */
  const open = (next) => {
    if (!overlay) window.history.pushState({ overlay: true }, '');
    setOverlay(next);
  };
  const close = useCallback(() => {
    if (window.history.state?.overlay) window.history.back();
    else setOverlay(null);
  }, []);
  useEffect(() => {
    const onBack = () => setOverlay(null);
    window.addEventListener('popstate', onBack);
    return () => window.removeEventListener('popstate', onBack);
  }, []);

  const install = useInstall({ toast, showSteps: () => open({ type: 'install' }) });

  /* ---------- saved / applied ---------- */
  const change = (id, next) => setTracker((t) => {
    const copy = { ...t };
    if (next) copy[id] = next; else delete copy[id];
    return copy;
  });
  const setStatus = (job, value) => {
    const old = tracker[job.id] || {};
    change(job.id, {
      ...old, status: value, at: Date.now(), job,                 // the job is kept, so it survives after leaving the list
      ...(isApplied(value) ? { applied_at: old.applied_at || Date.now() } : {}),
    });
  };
  const removeWithUndo = (job, msg) => {
    const old = tracker[job.id];
    change(job.id, null);
    toast(msg, 'Undo', () => change(job.id, old));
  };
  const actions = {
    setStatus,
    toggleSave: (job) => (tracker[job.id]?.status === 'saved' ? removeWithUndo(job, 'Removed from saved') : setStatus(job, 'saved')),
    remove: (job) => removeWithUndo(job, 'Removed from applied'),
    hide: (job) => {
      setStatus(job, 'hidden');
      close();
      toast('Job hidden', 'Undo', () => change(job.id, null));
    },
    unhide: (job) => change(job.id, null),
    setNote: (job, text) => setTracker((t) => (t[job.id] ? { ...t, [job.id]: { ...t[job.id], note: text.trim() ? text : undefined } } : t)),
    followedUp: (job) => {
      const old = tracker[job.id];
      change(job.id, { ...old, followed_up_at: Date.now() });
      toast('Next reminder in 7 days', 'Undo', () => change(job.id, old));
    },
    apply: (job) => { pendingApply.current = job; },              // ask "Did you apply?" when they come back
    share: async (job) => {
      const text = `${job.title}, ${job.company}\n${job.location} · ${expLabel(job)}`;
      if (navigator.share) {
        try { await navigator.share({ title: job.title, text, url: safeUrl(job.apply_url) }); return; } catch (e) { if (e?.name === 'AbortError') return; }
      }
      toast(await copyText(`${text}\n${job.apply_url}`) ? 'Job link copied' : 'Couldn’t copy the link');
    },
  };
  const onReturn = useRef();
  onReturn.current = () => {
    const job = pendingApply.current;
    pendingApply.current = null;
    if (job && !isApplied(tracker[job.id]?.status)) toast('Did you apply?', 'Mark applied', () => setStatus(job, 'applied'));
    if (Date.now() - loadedAt.current > 30 * 60 * 1000) load();
  };
  useEffect(() => {
    const onVisible = () => { if (document.visibilityState === 'visible') onReturn.current(); };
    document.addEventListener('visibilitychange', onVisible);
    return () => document.removeEventListener('visibilitychange', onVisible);
  }, []);

  /* ---------- what's on screen ---------- */
  const ctx = useMemo(() => ({ query, tracker, latest }), [query, tracker, latest]);
  const visible = useMemo(() => jobs.filter((j) => passes(j, f, ctx)), [jobs, f, ctx]);
  const counts = useMemo(() => countOptions(jobs, f, ctx), [jobs, f, ctx]);
  const tracked = (test) => Object.entries(tracker).filter(([, t]) => test(t.status))
    .sort(([, a], [, b]) => isDue(b) - isDue(a) || (b.at || 0) - (a.at || 0))
    .map(([id, t]) => jobs.find((j) => j.id === id) || t.job).filter(Boolean);
  const saved = tracked((s) => s === 'saved');
  const applied = tracked(isApplied);
  const due = applied.filter((j) => isDue(tracker[j.id])).length;
  const chips = activeFilters(f);
  const update = (patch) => setFilters((old) => ({ ...old, ...patch }));
  const reset = () => setFilters((old) => ({ ...DEFAULT_FILTERS, role: old.role, sort: old.sort }));
  const roleCount = (id) => jobs.filter((j) => (id === 'all' || j.roles?.[id]) && tracker[j.id]?.status !== 'hidden').length;
  const goTo = (id) => { setTab(id); setQuery(''); window.scrollTo({ top: 0 }); };

  const row = (job, grouped = false) => (
    <JobRow key={job.id} job={job} grouped={grouped} role={role} roleName={roleName} entry={tracker[job.id]}
      onOpen={() => open({ type: 'job', job })} onToggleSave={actions.toggleSave} onApply={actions.apply} />
  );
  const updated = data?.updated_at
    ? `Updated ${shortDate(data.updated_at)}, ${new Date(data.updated_at).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' })}`
    : status === 'loading' ? 'Loading…' : 'No connection';

  const search = (
    <label className="search">
      <Icon name="search" />
      <input type="search" value={typed} onChange={(e) => setQuery(e.target.value)} placeholder="Search jobs" aria-label="Search jobs"
        enterKeyHint="search" onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()} />
    </label>
  );
  const filterPanel = <Filters filters={f} counts={counts} onChange={update} roleLabel={role === 'all' ? roles.map((r) => r.label).join(' and ') : roleName(role)} onHelp={() => open({ type: 'help' })} />;

  let page;
  if (tab === 'details') {
    page = (
      <MyDetails profile={profile} setProfile={setProfile} toast={toast} install={install} onSteps={() => open({ type: 'install' })}
        onCopy={async (text) => { const ok = await copyText(text); if (!ok) toast('Couldn’t copy. Long-press the text instead.'); return ok; }}
        onBackup={() => downloadBackup(tracker, profile)}
        onRestore={async (e) => {
          const file = e.target.files?.[0];
          e.target.value = '';
          if (!file) return;
          try {
            const backup = JSON.parse(await file.text());
            if (!backup || (!backup.tracker && !backup.profile)) throw new Error('not a backup');
            const [next, added] = mergeTracker(tracker, backup.tracker);
            setTracker(next);
            setProfile((p) => mergeProfile(p, backup.profile));
            toast(`Backup restored: ${plural(added, 'job')}`);
          } catch { toast('That file isn’t an ECE Jobs backup'); }
        }} />
    );
  } else if (tab === 'jobs') {
    page = (
      <div className="split">
        <aside className="sidebar" aria-label="Filters">
          <div className="sidebar-head"><h2>Filters</h2>{chips.length > 0 && <button className="link" onClick={reset}>Clear all</button>}</div>
          {filterPanel}
        </aside>
        <div className="results">
          <div className="roles" role="group" aria-label="Role">
            {[{ id: 'all', label: 'All' }, ...roles].map((r) => (
              <button key={r.id} aria-pressed={role === r.id} onClick={() => update({ role: r.id })}>{r.label}<span className="n">{roleCount(r.id)}</span></button>
            ))}
          </div>
          <div className="toolbar">
            {search}
            <button className="btn filter-btn" onClick={() => open({ type: 'filters' })}><Icon name="filter" size={18} />Filters{chips.length > 0 && <span className="badge">{chips.length}</span>}</button>
          </div>
          {chips.length > 0 && (
            <ul className="chips" aria-label="Filters in use">
              {chips.map((c) => <li key={c.id}><button onClick={() => update(c.clear)} aria-label={`Remove filter: ${c.label}`}>{c.label}<Icon name="close" size={14} /></button></li>)}
              <li><button className="link" onClick={reset}>Clear all</button></li>
            </ul>
          )}
          <div className="summary">
            <p aria-live="polite">{data ? plural(visible.length, 'job') : ''}</p>
            <label>Sort <select value={f.sort} onChange={(e) => update({ sort: e.target.value })}><option value="best">Best match</option><option value="newest">Newest post</option></select></label>
          </div>
          {status === 'offline' && !data && <Empty title="No connection" text="Open the app again when you’re online." />}
          {data && !visible.length && (
            <Empty title="No jobs match" text={chips.length || query ? 'Remove a filter or change your search.' : 'New jobs arrive every morning.'}>
              {(chips.length > 0 || query) && <button className="btn" onClick={() => { reset(); setQuery(''); }}>Clear filters and search</button>}
            </Empty>
          )}
          {sections(visible, f).map((s) => (
            <section key={s.id}>
              {s.title && <h2 className="day">{s.title}<span className="n">{s.jobs.length}</span></h2>}
              {s.main ? (
                <>
                  <JobGroup title={role === 'all' ? 'Exact role jobs' : `${roleName(role)} jobs`} text="The job matches the role. Apply to these first." jobs={s.main} row={row} />
                  <JobGroup title="Related ECE jobs" text="Other jobs ECE freshers can apply for." jobs={s.other} row={row} />
                </>
              ) : <ul className="jobs">{s.jobs.map((j) => row(j))}</ul>}
            </section>
          ))}
        </div>
      </div>
    );
  } else {
    const all = tab === 'saved' ? saved : applied;
    const list = all.filter((j) => matchesText(j, query, tracker[j.id]?.note));
    page = (
      <div className="single">
        <div className="single-head"><h2>{tab === 'saved' ? 'Saved jobs' : 'Applications'}</h2>{tab === 'applied' && due > 0 && <p className="due">{plural(due, 'application needs', 'applications need')} a follow-up</p>}</div>
        {all.length > 5 && search}
        {!all.length && (tab === 'saved'
          ? <Empty title="Nothing saved yet" text="Tap the bookmark on a job to keep it here." />
          : <Empty title="No applications yet" text="Open a job and tap “Mark applied” after you apply." />)}
        {all.length > 0 && !list.length && <Empty title="No jobs match" text="Change your search." />}
        <ul className="jobs">{list.map((j) => row(j))}</ul>
      </div>
    );
  }

  // Everything outside an open sheet is blocked, so the message has to be inside it to stay clickable.
  const toastBox = <Toast note={note} onAction={() => { note.action(); setNote(null); }} />;
  const tabCount = { saved: saved.length, applied: applied.length };
  return (
    <>
      <header className="top">
        <div className="top-in">
          <img src="./icons/icon-192.png" alt="" width="32" height="32" />
          <div className="brand"><h1>ECE Jobs</h1><p>{updated}</p></div>
          <nav className="tabs" aria-label="Sections">
            {TABS.map(([id, label]) => (
              <button key={id} aria-current={tab === id ? 'page' : undefined} onClick={() => goTo(id)}>
                <span className="tab-icon"><Icon name={id} size={22} />{id === 'applied' && due > 0 && <span className="dot" />}</span>
                <span>{label}{tabCount[id] > 0 && <span className="n">{tabCount[id]}</span>}</span>
              </button>
            ))}
          </nav>
          {install.button && <button className="btn small" onClick={install.install}><Icon name="install" size={16} />Install</button>}
          <button className={`icon-btn${busy ? ' spin' : ''}`} onClick={refresh} disabled={busy} aria-label="Check for new jobs" title="Check for new jobs"><Icon name="refresh" /></button>
        </div>
      </header>
      <main>
        {install.banner && (
          <div className="install">
            <p><strong>Get the app.</strong> Opens from your phone like any other app.</p>
            <button className="btn small" onClick={install.install}>Install</button>
            <button className="icon-btn" onClick={() => { install.closeBanner(); toast('You can install later from the Install button at the top.'); }} aria-label="Not now"><Icon name="close" size={18} /></button>
          </div>
        )}
        {page}
      </main>

      {overlay?.type === 'filters' && (
        <Sheet title="Filters" onClose={close} toast={toastBox}
          headerExtra={chips.length > 0 && <button className="link" onClick={reset}>Clear all</button>}
          footer={<button className="btn primary" onClick={close}>{visible.length ? `Show ${plural(visible.length, 'job')}` : 'No jobs match'}</button>}>
          {filterPanel}
        </Sheet>
      )}
      {overlay?.type === 'job' && (
        <JobDetail key={overlay.job.id} job={overlay.job} role={role} roleName={roleName} roleSkills={roleSkills} entry={tracker[overlay.job.id]} actions={actions} onClose={close} toast={toastBox} />
      )}
      {overlay?.type === 'help' && <Help roles={roles} onClose={close} toast={toastBox} />}
      {overlay?.type === 'install' && <InstallSteps onClose={close} toast={toastBox} />}
      {!overlay && toastBox}
    </>
  );
}

function JobGroup({ title, text, jobs, row }) {
  if (!jobs.length) return null;
  return (
    <div className="job-group">
      <h3>{title}<span className="n">{jobs.length}</span></h3>
      <p className="muted small">{text}</p>
      <ul className="jobs">{jobs.map((j) => row(j, true))}</ul>
    </div>
  );
}

function Empty({ title, text, children }) {
  return <div className="empty"><h3>{title}</h3><p className="muted">{text}</p>{children}</div>;
}

function Toast({ note, onAction }) {
  return (
    <div className={note ? 'toast show' : 'toast'} role="status">
      {note && <><span>{note.msg}</span>{note.label && <button onClick={onAction}>{note.label}</button>}</>}
    </div>
  );
}

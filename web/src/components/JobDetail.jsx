import { APPLIED, FOLLOW_UP_DAYS, ago, daysSince, expLabel, isApplied, isDue, lastContact, roleInfo, safeUrl, shortDate } from '../jobs.js';
import Icon from './Icon.jsx';
import { Labels } from './JobRow.jsx';
import Sheet from './Sheet.jsx';

export default function JobDetail({ job, role, roleName, roleSkills, entry, actions, onClose, toast }) {
  const applied = isApplied(entry?.status);
  const saved = entry?.status === 'saved';
  const hidden = entry?.status === 'hidden';
  const mine = new Set(roleSkills(roleInfo(job, role).id));
  const facts = [
    ['Location', job.location], ['Experience', expLabel(job)],
    ['Work mode', job.mode === 'Not stated' ? '' : job.mode], ['Salary', job.salary],
    ['Posted', ago(job.posted_at).replace(/^Posted (.)/, (_, c) => c.toUpperCase())], ['Found on', job.trust === 'company' ? 'Company career page' : job.source],
  ].filter(([, v]) => v);
  return (
    <Sheet title="Job details" onClose={onClose} toast={toast}
      headerExtra={<button className="icon-btn" onClick={() => actions.share(job)} aria-label="Share this job" title="Share"><Icon name="share" /></button>}
      footer={(
        <>
          {!applied && <button className="btn" aria-pressed={saved} onClick={() => actions.toggleSave(job)}><Icon name="saved" size={18} fill={saved} />{saved ? 'Saved' : 'Save'}</button>}
          {!applied && <button className="btn" onClick={() => actions.setStatus(job, 'applied')}>Mark applied</button>}
          <a className="btn primary" href={safeUrl(job.apply_url)} target="_blank" rel="noopener noreferrer" onClick={() => actions.apply(job)}>{applied ? 'Open post' : 'Apply'}</a>
        </>
      )}>
      <h3 className="detail-title">{job.title}</h3>
      <p className="detail-company">{job.company}</p>
      <p className="labels"><Labels job={job} role={role} roleName={roleName} all /></p>

      {job.trust === 'verify' && <p className="callout">This company isn’t on our trusted list. Look it up before you apply, and never pay a fee.</p>}
      {isDue(entry) && (
        <div className="callout row">
          <span>No reply {daysSince(lastContact(entry))} days after you {entry.followed_up_at ? 'followed up' : 'applied'}. A short email can help.</span>
          <button className="btn small" onClick={() => actions.followedUp(job)}>I followed up</button>
        </div>
      )}

      <dl className="facts">{facts.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>

      {applied && (
        <section>
          <h4>Application</h4>
          <div className="row">
            <select value={entry.status} onChange={(e) => actions.setStatus(job, e.target.value)} aria-label="Application status">
              {Object.entries(APPLIED).map(([v, label]) => <option key={v} value={v}>{label}</option>)}
            </select>
            <button className="link" onClick={() => actions.remove(job)}>Remove from applied</button>
          </div>
          <p className="muted small">Applied {shortDate(entry.applied_at)}{entry.followed_up_at ? `, followed up ${shortDate(entry.followed_up_at)}` : ''}. We remind you after {FOLLOW_UP_DAYS} days without a reply.</p>
        </section>
      )}
      {(saved || applied) && (
        <section>
          <h4><label htmlFor="note">Your note</label></h4>
          <textarea id="note" rows={3} defaultValue={entry.note || ''} onChange={(e) => actions.setNote(job, e.target.value)}
            placeholder="Recruiter name, interview date, which resume you sent…" />
        </section>
      )}
      {job.skills?.length > 0 && (
        <section>
          <h4>Skills in this post</h4>
          <p className="skills">{job.skills.map((s) => <span key={s} className={mine.has(s) ? 'mine' : ''}>{s}</span>)}</p>
          <p className="muted small">Green ones are on the {roleName(roleInfo(job, role).id)} resumes.</p>
        </section>
      )}
      {job.snippet && <section><h4>About the job</h4><p className="snippet">{job.snippet}</p><p className="muted small">Open the post to read all of it.</p></section>}
      {job.links?.length > 1 && (
        <section><h4>Also posted on</h4><ul className="plain">{job.links.slice(1).map((l) => <li key={l.url}><a href={safeUrl(l.url)} target="_blank" rel="noopener noreferrer">{l.name}</a></li>)}</ul></section>
      )}
      {!applied && !saved && (
        <button className="link quiet" onClick={() => (hidden ? actions.unhide(job) : actions.hide(job))}>{hidden ? 'Show this job again' : 'Not interested, hide this job'}</button>
      )}
    </Sheet>
  );
}

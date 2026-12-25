import { APPLIED, ago, expLabel, isApplied, isDue, roleInfo, safeUrl } from '../jobs.js';
import Icon from './Icon.jsx';

export function Labels({ job, role, roleName, all = false, grouped = false }) {
  const info = roleInfo(job, role);
  return (
    <>
      {info.match && <span className="label good">Good match</span>}
      {(all || role === 'all') && info.tier === 'main' && <span className="label">{roleName(info.id)}</span>}
      {info.tier !== 'main' && !grouped && <span className="label">Related ECE</span>}
      {job.trust === 'verify' && <span className="label warn">Verify first</span>}
      {job.bond && <span className="label warn">Bond</span>}
      {job.training && <span className="label">Training + job</span>}
      {job.shift && <span className="label warn">Night shifts</span>}
    </>
  );
}

export default function JobRow({ job, role, roleName, entry, onOpen, onToggleSave, onApply, grouped }) {
  const saved = entry?.status === 'saved';
  return (
    <li className="job">
      <div className="job-main">
        <h3><button className="job-open" onClick={() => onOpen(job.id)}>{job.title}</button></h3>
        <p className="job-company">{job.company}{job.trust === 'company' && <span className="official" title="From the company's own career page"><Icon name="check" size={14} />Company site</span>}</p>
        <p className="job-meta"><span>{job.location}</span><span>{expLabel(job)}</span><span>{ago(job.posted_at) || 'Date not stated'}</span></p>
        <p className="labels">
          {isApplied(entry?.status) && <span className="label good">{APPLIED[entry.status]}</span>}
          {isDue(entry) && <span className="label warn">Follow up</span>}
          <Labels job={job} role={role} roleName={roleName} grouped={grouped} />
        </p>
        {entry?.note && <p className="job-note">{entry.note}</p>}
      </div>
      <div className="job-side">
        {!isApplied(entry?.status) && (
          <button className="icon-btn" aria-pressed={saved} onClick={() => onToggleSave(job)} aria-label={saved ? 'Remove from saved' : 'Save job'} title={saved ? 'Saved' : 'Save'}>
            <Icon name="saved" fill={saved} />
          </button>
        )}
        <a className="btn wide-only" href={safeUrl(job.apply_url)} target="_blank" rel="noopener noreferrer" onClick={() => onApply(job)}>Apply</a>
      </div>
    </li>
  );
}

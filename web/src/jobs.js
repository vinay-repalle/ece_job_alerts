// Pure helpers: which jobs to show, in what order, and how to word things. No React here.
export const DEFAULT_FILTERS = {
  role: 'all', tier: 'any', cities: [], exp: 'any', added: 'any', source: 'any', companies: [], modes: [],
  goodOnly: false, hideShift: false, showHidden: false, sort: 'best',
};
export const APPLIED = { applied: 'Applied', interview: 'Interview', offer: 'Offer', rejected: 'Not selected' };
export const isApplied = (status) => status in APPLIED;
export const FOLLOW_UP_DAYS = 7;

export const CHOICES = {
  tier: [['any', 'All'], ['main', 'Exact role'], ['other', 'Related ECE']],
  exp: [['any', 'Any'], ['fresher', 'Freshers'], ['1', 'Up to 1 year'], ['unstated', 'Not stated']],
  added: [['any', 'Any time'], ['1', 'Latest'], ['3', '3 days'], ['7', '7 days']],
  source: [['any', 'All'], ['company', 'Company site'], ['trusted', 'Trusted only']],
  modes: [['Office', 'Office'], ['Hybrid', 'Hybrid'], ['Remote', 'Remote']],
};
export const CITIES = ['Bangalore', 'Hyderabad', 'Chennai', 'Pune', 'Remote'];

const DAY = 86400000;
export const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
export const safeUrl = (u) => (/^https?:\/\//i.test(u || '') ? u : undefined);
export const localISO = (d = new Date()) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const toDate = (iso) => new Date(`${iso}T00:00:00`);
export const shortDate = (value) => new Date(value).toLocaleDateString(undefined, { day: 'numeric', month: 'short' });
export const daysSince = (ms) => Math.floor((Date.now() - ms) / DAY);

export function ago(iso) {
  if (!iso) return '';
  const d = daysSince(Date.parse(iso));
  return d <= 0 ? 'Posted today' : d === 1 ? 'Posted yesterday' : `Posted ${d} days ago`;
}
export function dayName(iso) {
  const yesterday = new Date();
  yesterday.setDate(yesterday.getDate() - 1);
  if (iso === localISO()) return 'Found today';
  if (iso === localISO(yesterday)) return 'Found yesterday';
  return `Found ${toDate(iso).toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'short' })}`;
}

/** What differs per role: tier (main / other ECE), score, ★ match. With "All roles", the best one wins. */
export function roleInfo(job, role) {
  const mine = job.roles || {};
  const id = role !== 'all' && mine[role] ? role : Object.keys(mine).sort((a, b) => mine[b].score - mine[a].score)[0];
  return { id, tier: 'other', score: 0, match: false, ...mine[id] };
}

export function expLabel(job) {
  if (!job.exp_text) return 'Experience not stated';
  return job.exp_text.replace(/^0\+ yrs · /, '').replace(' · ', ', ').replace(/^freshers ok$/, 'Freshers ok').replace(/^Fresher$/, 'Freshers ok');
}
const forFreshers = (job) => job.exp_min === 0;

const matchesText = (job, query, note = '') => {
  if (!query) return true;
  const hay = `${job.title} ${job.company} ${(job.skills || []).join(' ')} ${job.location} ${job.source} ${note}`.toLowerCase();
  return query.toLowerCase().split(/\s+/).every((w) => hay.includes(w));
};
export { matchesText };

/** `skip` leaves one filter out: used to count what each option of that filter would show. */
export function passes(job, f, { query = '', tracker = {}, latest = '', skip = '' } = {}) {
  const on = (key) => key !== skip;
  const info = roleInfo(job, f.role);
  if (f.role !== 'all' && !job.roles?.[f.role]) return false;
  if (!f.showHidden && tracker[job.id]?.status === 'hidden') return false;
  if (on('tier') && f.tier !== 'any' && info.tier !== f.tier) return false;
  if (on('cities') && f.cities.length && !f.cities.some((c) => job.location.includes(c))) return false;
  if (on('exp')) {
    if (f.exp === 'fresher' && !forFreshers(job)) return false;
    if (f.exp === '1' && !(job.exp_min != null && job.exp_min <= 1)) return false;
    if (f.exp === 'unstated' && job.exp_min != null) return false;
  }
  if (on('added') && f.added !== 'any' && latest
      && Math.round((toDate(latest) - toDate(job.first_seen)) / DAY) >= Number(f.added)) return false;
  if (on('source')) {
    if (f.source === 'company' && job.trust !== 'company') return false;
    if (f.source === 'trusted' && job.trust === 'verify') return false;
  }
  if (on('companies') && f.companies.length && !f.companies.includes(job.company)) return false;
  if (on('modes') && f.modes.length && !f.modes.includes(job.mode)) return false;
  if (f.goodOnly && !info.match) return false;
  if (f.hideShift && job.shift) return false;
  return matchesText(job, query, tracker[job.id]?.note);
}

/** How many jobs each option would give, with every other filter kept as it is. */
export function countOptions(jobs, f, ctx) {
  const count = (key, valueOf) => {
    const out = {};
    for (const job of jobs) {
      if (!passes(job, f, { ...ctx, skip: key })) continue;
      for (const v of valueOf(job)) out[v] = (out[v] || 0) + 1;
    }
    return out;
  };
  const single = (key) => Object.fromEntries(CHOICES[key].map(([v]) =>
    [v, jobs.filter((j) => passes(j, { ...f, [key]: v }, ctx)).length]));
  return {
    tier: single('tier'), exp: single('exp'), added: single('added'), source: single('source'),
    cities: count('cities', (j) => CITIES.filter((c) => j.location.includes(c))),
    companies: count('companies', (j) => [j.company]),
    modes: count('modes', (j) => [j.mode]),
  };
}

/** Removable chips for whatever is switched on (the role has its own switch, so it isn't listed). */
export function activeFilters(f) {
  const out = [];
  for (const key of ['tier', 'exp', 'added', 'source']) {
    if (f[key] !== 'any') out.push({ id: key, label: CHOICES[key].find(([v]) => v === f[key])?.[1] ?? f[key], clear: { [key]: 'any' } });
  }
  for (const key of ['cities', 'companies', 'modes']) {
    for (const v of f[key]) out.push({ id: `${key}:${v}`, label: v, clear: { [key]: f[key].filter((x) => x !== v) } });
  }
  if (f.goodOnly) out.push({ id: 'goodOnly', label: 'Good matches', clear: { goodOnly: false } });
  if (f.hideShift) out.push({ id: 'hideShift', label: 'No night shifts', clear: { hideShift: false } });
  if (f.showHidden) out.push({ id: 'showHidden', label: 'Showing hidden', clear: { showHidden: false } });
  return out;
}

/** Sections for the list. Best: by day found, exact-role jobs first, then related ECE jobs. Newest: by the date the company posted it. */
export function sections(jobs, f) {
  if (f.sort === 'newest') {
    return [{ id: 'newest', title: '', jobs: [...jobs].sort((a, b) => (b.posted_at || '').localeCompare(a.posted_at || '')) }];
  }
  const days = Map.groupBy ? Map.groupBy(jobs, (j) => j.first_seen) : jobs.reduce((m, j) => m.set(j.first_seen, [...(m.get(j.first_seen) || []), j]), new Map());
  return [...days].sort(([a], [b]) => b.localeCompare(a)).map(([day, list]) => {
    list.sort((a, b) => roleInfo(b, f.role).score - roleInfo(a, f.role).score);
    const tier = (t) => list.filter((j) => roleInfo(j, f.role).tier === t);
    return { id: day, title: dayName(day), jobs: list, main: tier('main'), other: tier('other') };
  });
}

export const lastContact = (t) => Math.max(t.applied_at || 0, t.followed_up_at || 0);
export const isDue = (t) => t?.status === 'applied' && Boolean(t.applied_at) && daysSince(lastContact(t)) >= FOLLOW_UP_DAYS;

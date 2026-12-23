// Backup file: read, check and merge. Newer entries win; nothing on this device is lost.
export function downloadBackup(tracker, profile) {
  const blob = new Blob([JSON.stringify({ version: 3, exported_at: new Date().toISOString(), tracker, profile }, null, 1)], { type: 'application/json' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `ece-jobs-backup-${new Date().toISOString().slice(0, 10)}.json`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

export function mergeTracker(mine, incoming) {
  const out = { ...mine };
  let added = 0;
  for (const [id, t] of Object.entries(incoming || {})) {
    if (!t || typeof t.status !== 'string') continue;
    if (!out[id] || (t.at || 0) > (out[id].at || 0)) { out[id] = t; added += 1; }
  }
  return [out, added];
}

export function mergeProfile(mine, incoming) {
  if (!incoming || typeof incoming.values !== 'object' || !incoming.values) return mine;
  const newer = (incoming.saved_at || 0) > (mine.saved_at || 0);
  const values = { ...mine.values };
  for (const [k, v] of Object.entries(incoming.values)) {
    if (typeof v === 'string' && v.trim() && (newer || !values[k]?.trim())) values[k] = v;
  }
  const known = new Set((mine.custom || []).map((c) => c.id));
  const extra = (Array.isArray(incoming.custom) ? incoming.custom : [])
    .filter((c) => c && typeof c.id === 'string' && !known.has(c.id)).map((c) => ({ id: c.id, label: String(c.label ?? '') }));
  return { ...mine, values, custom: [...(mine.custom || []), ...extra], saved_at: Math.max(mine.saved_at || 0, incoming.saved_at || 0) };
}

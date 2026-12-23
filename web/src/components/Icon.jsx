const PATHS = {
  jobs: <><rect x="3" y="7" width="18" height="13" rx="2.5" /><path d="M8.5 7V5.5A1.5 1.5 0 0 1 10 4h4a1.5 1.5 0 0 1 1.5 1.5V7M3 12.5h18" /></>,
  saved: <path d="M7 4h10a1 1 0 0 1 1 1v15l-6-4-6 4V5a1 1 0 0 1 1-1Z" />,
  applied: <><circle cx="12" cy="12" r="8.5" /><path d="m8 12.3 2.7 2.7L16 9.5" /></>,
  details: <><circle cx="12" cy="8.5" r="3.5" /><path d="M5 20c.8-3.6 3.5-5.5 7-5.5s6.2 1.9 7 5.5" /></>,
  search: <><circle cx="11" cy="11" r="6.5" /><path d="m20 20-4.2-4.2" /></>,
  filter: <path d="M4 6h16M7 12h10M10 18h4" />,
  close: <path d="m6 6 12 12M18 6 6 18" />,
  refresh: <path d="M20 11a8 8 0 1 0-2.3 5.7M20 4.5V11h-6.5" />,
  share: <><path d="M12 15V4M8 7.5 12 4l4 3.5" /><path d="M6 11v7a1.5 1.5 0 0 0 1.5 1.5h9A1.5 1.5 0 0 0 18 18v-7" /></>,
  hide: <><path d="M4 12s3-5.5 8-5.5S20 12 20 12s-3 5.5-8 5.5S4 12 4 12Z" /><path d="M5 19 19 5" /></>,
  install: <><path d="M12 4v11M8 11.5l4 4 4-4" /><path d="M5 19.5h14" /></>,
  check: <path d="m5 12.5 4.5 4.5L19 7.5" />,
};

export default function Icon({ name, size = 20, fill = false }) {
  return (
    <svg viewBox="0 0 24 24" width={size} height={size} aria-hidden="true" fill={fill ? 'currentColor' : 'none'}
      stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">{PATHS[name]}</svg>
  );
}

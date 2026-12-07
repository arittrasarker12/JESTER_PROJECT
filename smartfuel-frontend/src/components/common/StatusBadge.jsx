const STATUS_STYLES = {
  available: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
  low: 'bg-amber-50 text-amber-700 ring-amber-600/20',
  out: 'bg-red-50 text-red-700 ring-red-600/20',
  unknown: 'bg-slate-100 text-slate-600 ring-slate-500/20',
  offline: 'bg-slate-100 text-slate-600 ring-slate-500/20',
  pending: 'bg-amber-50 text-amber-700 ring-amber-600/20',
  accepted: 'bg-blue-50 text-blue-700 ring-blue-600/20',
  'ready for pickup': 'bg-indigo-50 text-indigo-700 ring-indigo-600/20',
  ready_for_pickup: 'bg-indigo-50 text-indigo-700 ring-indigo-600/20',
  'picked up': 'bg-cyan-50 text-cyan-700 ring-cyan-600/20',
  picked_up: 'bg-cyan-50 text-cyan-700 ring-cyan-600/20',
  'in transit': 'bg-sky-50 text-sky-700 ring-sky-600/20',
  in_transit: 'bg-sky-50 text-sky-700 ring-sky-600/20',
  delivered: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
  verified: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
  approved: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
  cancelled: 'bg-slate-100 text-slate-600 ring-slate-500/20',
  rejected: 'bg-red-50 text-red-700 ring-red-600/20',
};

const DOT_STYLES = {
  available: 'bg-emerald-500',
  low: 'bg-amber-500',
  out: 'bg-red-500',
  unknown: 'bg-slate-400',
  offline: 'bg-slate-400',
};

export default function StatusBadge({ status, showDot = true, className = '' }) {
  const label = status || 'Unknown';
  const key = String(label).trim().toLowerCase();
  const style = STATUS_STYLES[key] || STATUS_STYLES.unknown;
  const dot = DOT_STYLES[key];

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${style} ${className}`}
    >
      {showDot && dot && <span className={`h-1.5 w-1.5 rounded-full ${dot}`} aria-hidden="true" />}
      {label}
    </span>
  );
}

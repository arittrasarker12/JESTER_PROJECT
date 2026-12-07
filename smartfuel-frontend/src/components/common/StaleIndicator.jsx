import { AlertTriangle, Clock } from 'lucide-react';
import { STALE_STOCK_HOURS } from '../../utils/constants';
import { formatDateTime, formatRelativeTime, isStockStale } from '../../utils/formatters';

/**
 * Displays the last-updated timestamp and flags stock information older than 6 hours as stale.
 */
export default function StaleIndicator({
  updatedAt,
  thresholdHours = STALE_STOCK_HOURS,
  showAbsolute = false,
  className = '',
}) {
  const stale = isStockStale(updatedAt, thresholdHours);

  if (stale) {
    return (
      <span
        className={`inline-flex items-center gap-1 rounded-full bg-orange-50 px-2.5 py-0.5 text-xs font-semibold text-orange-800 ring-1 ring-inset ring-orange-600/25 ${className}`}
        title={`Last updated: ${formatDateTime(updatedAt)} (older than ${thresholdHours} hours)`}
      >
        <AlertTriangle className="h-3.5 w-3.5 text-orange-600" aria-hidden="true" />
        <span>
          Stale (&gt;{thresholdHours}h)
          {updatedAt ? ` · ${formatRelativeTime(updatedAt)}` : ''}
        </span>
      </span>
    );
  }

  return (
    <span
      className={`inline-flex items-center gap-1 text-xs text-slate-500 ${className}`}
      title={`Last updated: ${formatDateTime(updatedAt)}`}
    >
      <Clock className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
      <span>
        Updated {showAbsolute ? formatDateTime(updatedAt) : formatRelativeTime(updatedAt)}
      </span>
    </span>
  );
}

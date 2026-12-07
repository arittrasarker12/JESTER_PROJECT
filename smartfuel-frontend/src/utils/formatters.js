import { STALE_STOCK_HOURS } from './constants';

/**
 * Checks whether a stock timestamp is older than the stale threshold (default 6 hours).
 */
export function isStockStale(updatedAt, thresholdHours = STALE_STOCK_HOURS) {
  if (!updatedAt) return true;
  const updatedMs = new Date(updatedAt).getTime();
  if (Number.isNaN(updatedMs)) return true;
  const ageMs = Date.now() - updatedMs;
  return ageMs > thresholdHours * 60 * 60 * 1000;
}

/**
 * Formats an ISO timestamp into a concise human-readable local date/time.
 */
export function formatDateTime(value) {
  if (!value) return 'Never';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'Invalid date';
  return date.toLocaleString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

/**
 * Formats relative elapsed time (e.g., "15m ago", "7h ago").
 */
export function formatRelativeTime(value) {
  if (!value) return 'Unknown';
  const ms = new Date(value).getTime();
  if (Number.isNaN(ms)) return 'Unknown';
  const diffMin = Math.floor((Date.now() - ms) / 60000);
  if (diffMin < 1) return 'Just now';
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHours = Math.floor(diffMin / 60);
  if (diffHours < 24) return `${diffHours}h ago`;
  const diffDays = Math.floor(diffHours / 24);
  return `${diffDays}d ago`;
}

/**
 * Formats currency amounts cleanly.
 */
export function formatCurrency(amount, currency = 'BDT') {
  const num = Number(amount);
  if (Number.isNaN(num)) return `0.00 ${currency}`;
  return `${num.toFixed(2)} ${currency}`;
}

/**
 * Normalizes backend fuel status strings into canonical SRS display values.
 */
export function normalizeFuelStatus(status) {
  const key = String(status || '').trim().toLowerCase();
  if (key === 'available' || key === 'in_stock') return 'Available';
  if (key === 'low' || key === 'low_stock') return 'Low';
  if (key === 'out' || key === 'out_of_stock' || key === 'unavailable') return 'Out';
  return 'Unknown';
}

/**
 * Computes great-circle distance in kilometers between two lat/lng coordinates.
 */
export function calculateDistanceKm(lat1, lng1, lat2, lng2) {
  if (
    [lat1, lng1, lat2, lng2].some(
      (v) => v === null || v === undefined || Number.isNaN(Number(v))
    )
  ) {
    return null;
  }
  const toRad = (deg) => (Number(deg) * Math.PI) / 180;
  const R = 6371;
  const dLat = toRad(Number(lat2) - Number(lat1));
  const dLng = toRad(Number(lng2) - Number(lng1));
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLng / 2) ** 2;
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

/**
 * Extracts a clean user-facing error message from an Axios/FastAPI error response.
 */
export function extractErrorMessage(err, fallback = 'An unexpected error occurred.') {
  if (!err) return fallback;
  const detail = err?.response?.data?.detail;
  if (typeof detail === 'string' && detail.trim()) return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    return detail.map((d) => d.msg || JSON.stringify(d)).join(', ');
  }
  if (err?.response?.data?.message) return err.response.data.message;
  if (err?.code === 'ERR_NETWORK' || (!err?.response && err?.message === 'Network Error')) {
    return 'Cannot reach the SmartFuel backend API (http://localhost:8000). Start the FastAPI server and try again.';
  }
  if (err?.message) return err.message;
  return fallback;
}

import { describe, expect, it } from 'vitest';
import {
  calculateDistanceKm,
  extractErrorMessage,
  isStockStale,
  normalizeFuelStatus,
} from '../utils/formatters';

describe('formatters & SRS rules', () => {
  it('flags stock older than 6 hours as stale and <= 6 hours as fresh', () => {
    const twoHoursAgo = new Date(Date.now() - 2 * 60 * 60 * 1000).toISOString();
    const sevenHoursAgo = new Date(Date.now() - 7 * 60 * 60 * 1000).toISOString();

    expect(isStockStale(twoHoursAgo)).toBe(false);
    expect(isStockStale(sevenHoursAgo)).toBe(true);
    expect(isStockStale(null)).toBe(true);
    expect(isStockStale('not-a-date')).toBe(true);
  });

  it('normalizes fuel status strings to Available, Low, Out, Unknown', () => {
    expect(normalizeFuelStatus('available')).toBe('Available');
    expect(normalizeFuelStatus('LOW_STOCK')).toBe('Low');
    expect(normalizeFuelStatus('Out')).toBe('Out');
    expect(normalizeFuelStatus('something_else')).toBe('Unknown');
    expect(normalizeFuelStatus(undefined)).toBe('Unknown');
  });

  it('calculates haversine distance accurately', () => {
    const dist = calculateDistanceKm(23.8103, 90.4125, 23.8103, 90.4125);
    expect(dist).toBe(0);

    const distFar = calculateDistanceKm(23.8103, 90.4125, 23.75, 90.39);
    expect(distFar).toBeGreaterThan(6);
    expect(distFar).toBeLessThan(8);
  });

  it('extracts FastAPI string and validation-array errors cleanly', () => {
    expect(
      extractErrorMessage({ response: { data: { detail: 'Invalid credentials' } } })
    ).toBe('Invalid credentials');

    expect(
      extractErrorMessage({
        response: { data: { detail: [{ msg: 'Field required' }] } },
      })
    ).toBe('Field required');

    expect(
      extractErrorMessage({ code: 'ERR_NETWORK', message: 'Network Error' })
    ).toContain('Cannot reach the SmartFuel backend API');
  });
});

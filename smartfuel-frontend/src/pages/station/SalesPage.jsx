import { useCallback, useEffect, useState } from 'react';
import { Receipt } from 'lucide-react';
import DashboardLayout from '../../components/layout/DashboardLayout';
import StatusBadge from '../../components/common/StatusBadge';
import AlertBanner from '../../components/common/AlertBanner';
import LoadingSpinner from '../../components/common/LoadingSpinner';
import { STATION_NAV_ITEMS } from './stationNav';
import { stationService } from '../../services/stationService';
import { FUEL_GRADES } from '../../utils/constants';
import {
  extractErrorMessage,
  formatCurrency,
  formatDateTime,
  normalizeFuelStatus,
} from '../../utils/formatters';

export default function SalesPage() {
  const [inventory, setInventory] = useState([]);
  const [sales, setSales] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const [form, setForm] = useState({
    fuel_grade: FUEL_GRADES[0],
    liters_sold: '',
    total_amount: '',
    notes: '',
  });
  const [submitting, setSubmitting] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [invRes, salesRes] = await Promise.all([
        stationService.getInventory(),
        stationService.getSales(),
      ]);
      setInventory(Array.isArray(invRes) ? invRes : invRes?.inventory || []);
      setSales(Array.isArray(salesRes) ? salesRes : salesRes?.sales || []);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load stock and sales records.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleRecordSale = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setError('');
    setSuccess('');
    try {
      await stationService.recordSale({
        fuel_grade: form.fuel_grade,
        liters_sold: Number(form.liters_sold),
        total_amount: Number(form.total_amount),
        notes: form.notes.trim(),
      });
      setSuccess(`Recorded ${form.liters_sold} L sale of ${form.fuel_grade}.`);
      setForm((prev) => ({ ...prev, liters_sold: '', total_amount: '', notes: '' }));
      loadData();
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to record fuel sale.'));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <DashboardLayout
      title="Fuel Sales & Stock Log"
      subtitle="Record pump sales and view live remaining inventory alongside recent sales"
      navItems={STATION_NAV_ITEMS}
    >
      {error && (
        <AlertBanner type="error" message={error} onClose={() => setError('')} className="mb-4" />
      )}
      {success && (
        <AlertBanner
          type="success"
          message={success}
          onClose={() => setSuccess('')}
          className="mb-4"
        />
      )}

      {loading ? (
        <LoadingSpinner label="Loading sales and stock..." />
      ) : (
        <div className="space-y-6">
          {/* Quick Current Stock Strip */}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {inventory.map((item) => {
              const grade = item.fuel_grade || item.grade;
              return (
                <div
                  key={grade}
                  className="flex items-center justify-between rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
                >
                  <div>
                    <p className="text-xs font-semibold uppercase text-slate-500">{grade}</p>
                    <p className="text-lg font-bold text-slate-900">{item.quantity_liters ?? 0} L</p>
                  </div>
                  <StatusBadge status={normalizeFuelStatus(item.status)} />
                </div>
              );
            })}
          </div>

          <div className="grid gap-6 lg:grid-cols-3">
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-1">
              <div className="mb-4 flex items-center gap-2">
                <Receipt className="h-5 w-5 text-emerald-600" />
                <h2 className="text-base font-semibold text-slate-900">Record Fuel Sale</h2>
              </div>

              <form onSubmit={handleRecordSale} className="space-y-3">
                <div>
                  <label htmlFor="sale-grade" className="block text-xs font-semibold text-slate-700">
                    Fuel Grade
                  </label>
                  <select
                    id="sale-grade"
                    value={form.fuel_grade}
                    onChange={(e) => setForm((p) => ({ ...p, fuel_grade: e.target.value }))}
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  >
                    {FUEL_GRADES.map((g) => (
                      <option key={g} value={g}>
                        {g}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label htmlFor="sale-liters" className="block text-xs font-semibold text-slate-700">
                    Liters Sold
                  </label>
                  <input
                    id="sale-liters"
                    type="number"
                    min="0.1"
                    step="0.1"
                    required
                    value={form.liters_sold}
                    onChange={(e) => setForm((p) => ({ ...p, liters_sold: e.target.value }))}
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>

                <div>
                  <label htmlFor="sale-amount" className="block text-xs font-semibold text-slate-700">
                    Total Amount
                  </label>
                  <input
                    id="sale-amount"
                    type="number"
                    min="0"
                    step="0.01"
                    required
                    value={form.total_amount}
                    onChange={(e) => setForm((p) => ({ ...p, total_amount: e.target.value }))}
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>

                <div>
                  <label htmlFor="sale-notes" className="block text-xs font-semibold text-slate-700">
                    Notes (Optional)
                  </label>
                  <input
                    id="sale-notes"
                    type="text"
                    value={form.notes}
                    onChange={(e) => setForm((p) => ({ ...p, notes: e.target.value }))}
                    placeholder="Pump #2"
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>

                <button
                  type="submit"
                  disabled={submitting}
                  className="w-full rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
                >
                  {submitting ? 'Recording sale...' : 'Record Sale'}
                </button>
              </form>
            </section>

            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-2">
              <h2 className="mb-4 text-base font-semibold text-slate-900">Recent Sales</h2>
              {sales.length === 0 ? (
                <p className="text-sm text-slate-500">No sales recorded yet.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead>
                      <tr className="border-b border-slate-100 text-xs uppercase text-slate-500">
                        <th className="py-2 pr-4">Time</th>
                        <th className="py-2 px-3">Grade</th>
                        <th className="py-2 px-3">Liters</th>
                        <th className="py-2 pl-3">Amount</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {sales.map((s) => (
                        <tr key={s.id}>
                          <td className="py-2.5 pr-4 text-xs text-slate-600">
                            {formatDateTime(s.sold_at || s.created_at)}
                          </td>
                          <td className="py-2.5 px-3 font-medium text-slate-900">
                            {s.fuel_grade}
                          </td>
                          <td className="py-2.5 px-3">{s.liters_sold ?? s.liters} L</td>
                          <td className="py-2.5 pl-3 font-semibold text-emerald-700">
                            {formatCurrency(s.total_amount)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </div>
        </div>
      )}
    </DashboardLayout>
  );
}

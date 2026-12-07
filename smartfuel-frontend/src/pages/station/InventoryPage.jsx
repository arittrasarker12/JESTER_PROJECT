import { useCallback, useEffect, useState } from 'react';
import { Fuel, Save } from 'lucide-react';
import DashboardLayout from '../../components/layout/DashboardLayout';
import StatusBadge from '../../components/common/StatusBadge';
import StaleIndicator from '../../components/common/StaleIndicator';
import AlertBanner from '../../components/common/AlertBanner';
import LoadingSpinner from '../../components/common/LoadingSpinner';
import { STATION_NAV_ITEMS } from './stationNav';
import { stationService } from '../../services/stationService';
import { FUEL_GRADES, FUEL_STATUS } from '../../utils/constants';
import { extractErrorMessage, normalizeFuelStatus } from '../../utils/formatters';

export default function InventoryPage() {
  const [inventory, setInventory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const [form, setForm] = useState({
    fuel_grade: FUEL_GRADES[0],
    quantity_liters: '',
    status: FUEL_STATUS.AVAILABLE,
  });
  const [saving, setSaving] = useState(false);

  const loadInventory = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await stationService.getInventory();
      setInventory(Array.isArray(res) ? res : res?.inventory || []);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load fuel inventory.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadInventory();
  }, [loadInventory]);

  const handleUpdate = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError('');
    setSuccess('');
    try {
      await stationService.updateInventory(form.fuel_grade, {
        quantity_liters: Number(form.quantity_liters),
        status: form.status,
      });
      setSuccess(`Updated ${form.fuel_grade} inventory successfully.`);
      setForm((prev) => ({ ...prev, quantity_liters: '' }));
      loadInventory();
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to update inventory.'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <DashboardLayout
      title="Fuel Inventory Management"
      subtitle="Update fuel stock levels and availability status by grade (keep updates fresher than 6 hours)"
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
        <LoadingSpinner label="Loading inventory..." />
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-1">
            <div className="mb-4 flex items-center gap-2">
              <Fuel className="h-5 w-5 text-emerald-600" />
              <h2 className="text-base font-semibold text-slate-900">Update Fuel Grade</h2>
            </div>

            <form onSubmit={handleUpdate} className="space-y-4">
              <div>
                <label htmlFor="inv-grade" className="block text-xs font-semibold text-slate-700">
                  Fuel Grade
                </label>
                <select
                  id="inv-grade"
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
                <label htmlFor="inv-qty" className="block text-xs font-semibold text-slate-700">
                  Current Quantity (Liters)
                </label>
                <input
                  id="inv-qty"
                  type="number"
                  min="0"
                  step="1"
                  required
                  value={form.quantity_liters}
                  onChange={(e) => setForm((p) => ({ ...p, quantity_liters: e.target.value }))}
                  placeholder="e.g. 4500"
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>

              <div>
                <label htmlFor="inv-status" className="block text-xs font-semibold text-slate-700">
                  Availability Status
                </label>
                <select
                  id="inv-status"
                  value={form.status}
                  onChange={(e) => setForm((p) => ({ ...p, status: e.target.value }))}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                >
                  {Object.values(FUEL_STATUS).map((st) => (
                    <option key={st} value={st}>
                      {st}
                    </option>
                  ))}
                </select>
              </div>

              <button
                type="submit"
                disabled={saving}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
              >
                <Save className="h-4 w-4" />
                <span>{saving ? 'Updating...' : 'Save Inventory'}</span>
              </button>
            </form>
          </section>

          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-2">
            <h2 className="mb-4 text-base font-semibold text-slate-900">Current Fuel Grades</h2>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-slate-100 text-xs uppercase text-slate-500">
                    <th className="py-2.5 pr-4">Fuel Grade</th>
                    <th className="py-2.5 px-3">Stock (L)</th>
                    <th className="py-2.5 px-3">Status</th>
                    <th className="py-2.5 pl-3">Last Updated / Freshness</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {inventory.map((item) => {
                    const grade = item.fuel_grade || item.grade;
                    return (
                      <tr key={grade}>
                        <td className="py-3 pr-4 font-semibold text-slate-900">{grade}</td>
                        <td className="py-3 px-3">{item.quantity_liters ?? 0} L</td>
                        <td className="py-3 px-3">
                          <StatusBadge status={normalizeFuelStatus(item.status)} />
                        </td>
                        <td className="py-3 pl-3">
                          <StaleIndicator updatedAt={item.updated_at || item.last_updated_at} />
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}
    </DashboardLayout>
  );
}

import { useCallback, useEffect, useState } from 'react';
import { DollarSign, Save, Settings } from 'lucide-react';
import DashboardLayout from '../../components/layout/DashboardLayout';
import AlertBanner from '../../components/common/AlertBanner';
import LoadingSpinner from '../../components/common/LoadingSpinner';
import { ADMIN_NAV_ITEMS } from './adminNav';
import { adminService } from '../../services/adminService';
import { FUEL_GRADES } from '../../utils/constants';
import { extractErrorMessage, formatDateTime } from '../../utils/formatters';

export default function PricingSettingsPage() {
  const [prices, setPrices] = useState([]);
  const [priceInputs, setPriceInputs] = useState({});
  const [settings, setSettings] = useState({
    low_stock_threshold_liters: '500',
    stale_stock_hours: '6',
    delivery_fee: '50',
    max_delivery_distance_km: '25',
    max_order_liters: '100',
  });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [savingGrade, setSavingGrade] = useState('');
  const [savingSettings, setSavingSettings] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [priceRes, settingsRes] = await Promise.all([
        adminService.getOfficialPrices(),
        adminService.getSettings(),
      ]);
      const priceList = Array.isArray(priceRes) ? priceRes : priceRes?.prices || [];
      setPrices(priceList);

      const nextInputs = {};
      FUEL_GRADES.forEach((g) => {
        const match = priceList.find((p) => (p.fuel_grade || p.grade) === g);
        nextInputs[g] = match ? String(match.price_per_liter ?? match.price ?? '') : '';
      });
      setPriceInputs(nextInputs);

      if (settingsRes) {
        setSettings({
          low_stock_threshold_liters: String(settingsRes.low_stock_threshold_liters ?? 500),
          stale_stock_hours: String(settingsRes.stale_stock_hours ?? 6),
          delivery_fee: String(settingsRes.delivery_fee ?? 50),
          max_delivery_distance_km: String(settingsRes.max_delivery_distance_km ?? 25),
          max_order_liters: String(settingsRes.max_order_liters ?? 100),
        });
      }
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load pricing and settings.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleSavePrice = async (grade) => {
    setSavingGrade(grade);
    setError('');
    setSuccess('');
    try {
      await adminService.updateOfficialPrice(grade, Number(priceInputs[grade]));
      setSuccess(`Updated official price for ${grade}.`);
      loadData();
    } catch (err) {
      setError(extractErrorMessage(err, `Failed to update ${grade} price.`));
    } finally {
      setSavingGrade('');
    }
  };

  const handleSaveSettings = async (e) => {
    e.preventDefault();
    setSavingSettings(true);
    setError('');
    setSuccess('');
    try {
      await adminService.updateSettings({
        low_stock_threshold_liters: Number(settings.low_stock_threshold_liters),
        stale_stock_hours: Number(settings.stale_stock_hours),
        delivery_fee: Number(settings.delivery_fee),
        max_delivery_distance_km: Number(settings.max_delivery_distance_km),
        max_order_liters: Number(settings.max_order_liters),
      });
      setSuccess('Alert thresholds and delivery settings saved.');
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to save system settings.'));
    } finally {
      setSavingSettings(false);
    }
  };

  return (
    <DashboardLayout
      title="Official Fuel Prices & System Settings"
      subtitle="Manage regulated fuel prices, alert thresholds, and delivery rules"
      navItems={ADMIN_NAV_ITEMS}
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
        <LoadingSpinner label="Loading pricing and configuration..." />
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          {/* Official Fuel Prices */}
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="mb-4 flex items-center gap-2">
              <DollarSign className="h-5 w-5 text-emerald-600" />
              <h2 className="text-base font-semibold text-slate-900">Manage Official Fuel Prices</h2>
            </div>

            <div className="space-y-3">
              {FUEL_GRADES.map((grade) => {
                const record = prices.find((p) => (p.fuel_grade || p.grade) === grade);
                return (
                  <div
                    key={grade}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-100 bg-slate-50 p-3.5"
                  >
                    <div>
                      <p className="text-sm font-bold text-slate-900">{grade}</p>
                      <p className="text-xs text-slate-500">
                        {record?.updated_at
                          ? `Last updated: ${formatDateTime(record.updated_at)}`
                          : 'Not yet published'}
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <input
                        type="number"
                        min="0"
                        step="0.01"
                        aria-label={`${grade} official price`}
                        value={priceInputs[grade] ?? ''}
                        onChange={(e) =>
                          setPriceInputs((p) => ({ ...p, [grade]: e.target.value }))
                        }
                        className="w-28 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
                      />
                      <button
                        type="button"
                        disabled={savingGrade === grade || !priceInputs[grade]}
                        onClick={() => handleSavePrice(grade)}
                        className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
                      >
                        <Save className="h-3.5 w-3.5" />
                        <span>{savingGrade === grade ? 'Saving...' : 'Save'}</span>
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          </section>

          {/* Alert Thresholds & Delivery Settings */}
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="mb-4 flex items-center gap-2">
              <Settings className="h-5 w-5 text-emerald-600" />
              <h2 className="text-base font-semibold text-slate-900">
                Alert Thresholds &amp; Delivery Settings
              </h2>
            </div>

            <form onSubmit={handleSaveSettings} className="space-y-4">
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label htmlFor="set-low-stock" className="block text-xs font-semibold text-slate-700">
                    Low Stock Alert Threshold (Liters)
                  </label>
                  <input
                    id="set-low-stock"
                    type="number"
                    min="0"
                    required
                    value={settings.low_stock_threshold_liters}
                    onChange={(e) =>
                      setSettings((p) => ({ ...p, low_stock_threshold_liters: e.target.value }))
                    }
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label htmlFor="set-stale-hours" className="block text-xs font-semibold text-slate-700">
                    Stale Stock Threshold (Hours)
                  </label>
                  <input
                    id="set-stale-hours"
                    type="number"
                    min="1"
                    required
                    value={settings.stale_stock_hours}
                    onChange={(e) =>
                      setSettings((p) => ({ ...p, stale_stock_hours: e.target.value }))
                    }
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
              </div>

              <div className="grid gap-3 sm:grid-cols-3">
                <div>
                  <label htmlFor="set-del-fee" className="block text-xs font-semibold text-slate-700">
                    Delivery Fee
                  </label>
                  <input
                    id="set-del-fee"
                    type="number"
                    min="0"
                    step="0.5"
                    required
                    value={settings.delivery_fee}
                    onChange={(e) =>
                      setSettings((p) => ({ ...p, delivery_fee: e.target.value }))
                    }
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label htmlFor="set-max-dist" className="block text-xs font-semibold text-slate-700">
                    Max Distance (km)
                  </label>
                  <input
                    id="set-max-dist"
                    type="number"
                    min="1"
                    required
                    value={settings.max_delivery_distance_km}
                    onChange={(e) =>
                      setSettings((p) => ({ ...p, max_delivery_distance_km: e.target.value }))
                    }
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label htmlFor="set-max-liters" className="block text-xs font-semibold text-slate-700">
                    Max Order (Liters)
                  </label>
                  <input
                    id="set-max-liters"
                    type="number"
                    min="1"
                    required
                    value={settings.max_order_liters}
                    onChange={(e) =>
                      setSettings((p) => ({ ...p, max_order_liters: e.target.value }))
                    }
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={savingSettings}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
              >
                <Save className="h-4 w-4" />
                <span>{savingSettings ? 'Saving settings...' : 'Save Settings'}</span>
              </button>
            </form>
          </section>
        </div>
      )}
    </DashboardLayout>
  );
}

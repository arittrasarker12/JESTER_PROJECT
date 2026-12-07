import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Activity, Building2, Settings, ShieldAlert, Truck } from 'lucide-react';
import DashboardLayout from '../../components/layout/DashboardLayout';
import StatCard from '../../components/common/StatCard';
import AlertBanner from '../../components/common/AlertBanner';
import LoadingSpinner from '../../components/common/LoadingSpinner';
import { ADMIN_NAV_ITEMS } from './adminNav';
import { adminService } from '../../services/adminService';
import { extractErrorMessage, formatCurrency, formatDateTime } from '../../utils/formatters';

export default function AdminDashboard() {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [dashboard, setDashboard] = useState(null);
  const [prices, setPrices] = useState([]);

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      setError('');
      try {
        const [dashRes, pricesRes] = await Promise.all([
          adminService.getDashboard(),
          adminService.getOfficialPrices(),
        ]);
        if (!active) return;
        setDashboard(dashRes);
        setPrices(Array.isArray(pricesRes) ? pricesRes : pricesRes?.prices || []);
      } catch (err) {
        if (active) setError(extractErrorMessage(err, 'Failed to load admin dashboard.'));
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, []);

  return (
    <DashboardLayout
      title="Admin Dashboard"
      subtitle="Platform governance, verifications, official fuel pricing & order monitoring"
      navItems={ADMIN_NAV_ITEMS}
    >
      {error && (
        <AlertBanner type="error" message={error} onClose={() => setError('')} className="mb-6" />
      )}

      {loading ? (
        <LoadingSpinner label="Loading admin overview..." />
      ) : (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard
              title="Pending Stations"
              value={dashboard?.pending_stations_count ?? 0}
              subtitle="Awaiting verification"
              icon={Building2}
              accent="amber"
            />
            <StatCard
              title="Pending Partners"
              value={dashboard?.pending_partners_count ?? 0}
              subtitle="Delivery partner reviews"
              icon={Truck}
              accent="sky"
            />
            <StatCard
              title="Verified Stations"
              value={dashboard?.verified_stations_count ?? 0}
              subtitle="Active in customer map"
              icon={ShieldAlert}
              accent="emerald"
            />
            <StatCard
              title="Total Orders"
              value={dashboard?.total_orders_count ?? 0}
              subtitle={`${dashboard?.active_deliveries_count ?? 0} in active delivery`}
              icon={Activity}
              accent="violet"
            />
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="mb-4 flex items-center justify-between">
                <h2 className="text-base font-semibold text-slate-900">Official Fuel Prices</h2>
                <Link
                  to="/admin/settings"
                  className="text-xs font-semibold text-emerald-600 hover:text-emerald-700"
                >
                  Manage Prices &rarr;
                </Link>
              </div>
              {prices.length === 0 ? (
                <p className="text-sm text-slate-500">No official prices configured yet.</p>
              ) : (
                <div className="space-y-2.5">
                  {prices.map((p) => {
                    const grade = p.fuel_grade || p.grade;
                    return (
                      <div
                        key={grade}
                        className="flex items-center justify-between rounded-xl bg-slate-50 px-4 py-3"
                      >
                        <div>
                          <p className="text-sm font-semibold text-slate-900">{grade}</p>
                          <p className="text-xs text-slate-500">
                            Updated {formatDateTime(p.updated_at)}
                          </p>
                        </div>
                        <span className="text-sm font-bold text-emerald-700">
                          {formatCurrency(p.price_per_liter ?? p.price)} / L
                        </span>
                      </div>
                    );
                  })}
                </div>
              )}
            </section>

            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <h2 className="mb-4 text-base font-semibold text-slate-900">Quick Admin Actions</h2>
              <div className="grid gap-3">
                <Link
                  to="/admin/verifications"
                  className="flex items-center justify-between rounded-xl border border-slate-200 p-4 hover:border-emerald-300 hover:bg-emerald-50/40"
                >
                  <div>
                    <p className="text-sm font-semibold text-slate-900">
                      Review Station &amp; Partner Verifications
                    </p>
                    <p className="text-xs text-slate-500">
                      Approve or reject pending registrations
                    </p>
                  </div>
                  <span className="text-sm font-semibold text-emerald-600">&rarr;</span>
                </Link>

                <Link
                  to="/admin/settings"
                  className="flex items-center justify-between rounded-xl border border-slate-200 p-4 hover:border-emerald-300 hover:bg-emerald-50/40"
                >
                  <div className="flex items-center gap-3">
                    <Settings className="h-5 w-5 text-slate-500" />
                    <div>
                      <p className="text-sm font-semibold text-slate-900">
                        Alert Thresholds &amp; Delivery Settings
                      </p>
                      <p className="text-xs text-slate-500">
                        Configure low-stock alerts, stale hours, and delivery fees
                      </p>
                    </div>
                  </div>
                  <span className="text-sm font-semibold text-emerald-600">&rarr;</span>
                </Link>

                <Link
                  to="/admin/monitoring"
                  className="flex items-center justify-between rounded-xl border border-slate-200 p-4 hover:border-emerald-300 hover:bg-emerald-50/40"
                >
                  <div>
                    <p className="text-sm font-semibold text-slate-900">
                      Monitor Orders &amp; Deliveries
                    </p>
                    <p className="text-xs text-slate-500">
                      Inspect live order lifecycle across all stations and riders
                    </p>
                  </div>
                  <span className="text-sm font-semibold text-emerald-600">&rarr;</span>
                </Link>
              </div>
            </section>
          </div>
        </div>
      )}
    </DashboardLayout>
  );
}

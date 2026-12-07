import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Bell, Car, Fuel, MapPin, ShoppingBag, Sparkles, Star } from 'lucide-react';
import DashboardLayout from '../../components/layout/DashboardLayout';
import StatCard from '../../components/common/StatCard';
import StatusBadge from '../../components/common/StatusBadge';
import PredictionBadge from '../../components/common/PredictionBadge';
import StaleIndicator from '../../components/common/StaleIndicator';
import AlertBanner from '../../components/common/AlertBanner';
import LoadingSpinner from '../../components/common/LoadingSpinner';
import EmptyState from '../../components/common/EmptyState';
import { CUSTOMER_NAV_ITEMS } from './customerNav';
import { customerService } from '../../services/customerService';
import { extractErrorMessage, formatCurrency, normalizeFuelStatus } from '../../utils/formatters';

export default function CustomerDashboard() {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [dashboard, setDashboard] = useState(null);
  const [prices, setPrices] = useState([]);
  const [stockSummary, setStockSummary] = useState(null);
  const [recommendations, setRecommendations] = useState([]);
  const [reminders, setReminders] = useState([]);

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      setError('');
      try {
        const [dashRes, priceRes, stockRes, recRes, remRes] = await Promise.all([
          customerService.getDashboardSummary(),
          customerService.getOfficialPrices(),
          customerService.getStockSummary(),
          customerService.getRecommendations(),
          customerService.getRefuelingReminders(),
        ]);
        if (!active) return;
        setDashboard(dashRes);
        setPrices(Array.isArray(priceRes) ? priceRes : priceRes?.prices || []);
        setStockSummary(stockRes);
        setRecommendations(
          Array.isArray(recRes) ? recRes : recRes?.recommendations || []
        );
        setReminders(Array.isArray(remRes) ? remRes : remRes?.reminders || []);
      } catch (err) {
        if (active) setError(extractErrorMessage(err, 'Failed to load customer dashboard.'));
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, []);

  const gradeSummaries = stockSummary?.by_grade || stockSummary?.grades || [];

  return (
    <DashboardLayout
      title="Customer Dashboard"
      subtitle="Live station availability, official prices, AI recommendations & delivery overview"
      navItems={CUSTOMER_NAV_ITEMS}
    >
      {error && (
        <AlertBanner
          type="error"
          message={error}
          onClose={() => setError('')}
          className="mb-6"
        />
      )}

      {loading ? (
        <LoadingSpinner label="Loading customer dashboard..." />
      ) : (
        <div className="space-y-6">
          {/* KPI Summary */}
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard
              title="Verified Stations"
              value={dashboard?.verified_stations_count ?? stockSummary?.total_stations ?? 0}
              subtitle="Across active network"
              icon={MapPin}
              accent="emerald"
            />
            <StatCard
              title="Active Orders"
              value={dashboard?.active_orders_count ?? 0}
              subtitle="Pending or in delivery"
              icon={ShoppingBag}
              accent="sky"
            />
            <StatCard
              title="My Vehicles"
              value={dashboard?.vehicles_count ?? 0}
              subtitle="Tracked for fill-up & reminders"
              icon={Car}
              accent="amber"
            />
            <StatCard
              title="Refueling Reminders"
              value={reminders.length}
              subtitle="AI-based fuel schedule"
              icon={Bell}
              accent="violet"
              badge={<PredictionBadge />}
            />
          </div>

          {/* Official Fuel Prices */}
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold text-slate-900">Official Fuel Prices</h2>
                <p className="text-xs text-slate-500">
                  Government/Admin regulated prices per liter
                </p>
              </div>
              <Link
                to="/customer/stations"
                className="text-xs font-semibold text-emerald-600 hover:text-emerald-700"
              >
                Explore Station Map &rarr;
              </Link>
            </div>
            {prices.length === 0 ? (
              <p className="text-sm text-slate-500">No official price records returned.</p>
            ) : (
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                {prices.map((p) => {
                  const grade = p.fuel_grade || p.grade;
                  return (
                    <div
                      key={grade}
                      className="rounded-xl border border-slate-100 bg-slate-50 p-3.5"
                    >
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-semibold uppercase text-slate-500">
                          {grade}
                        </span>
                        <Fuel className="h-4 w-4 text-emerald-600" aria-hidden="true" />
                      </div>
                      <p className="mt-1.5 text-lg font-bold text-slate-900">
                        {formatCurrency(p.price_per_liter ?? p.price)} / L
                      </p>
                      <div className="mt-1">
                        <StaleIndicator updatedAt={p.updated_at} />
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </section>

          {/* Today's Stock View & System-Wide Stock Summary */}
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold text-slate-900">
                  Today&apos;s Stock &amp; System-Wide Summary
                </h2>
                <p className="text-xs text-slate-500">
                  Aggregated availability across verified stations (updates older than 6h are flagged stale)
                </p>
              </div>
              {stockSummary?.updated_at && (
                <StaleIndicator updatedAt={stockSummary.updated_at} />
              )}
            </div>

            {gradeSummaries.length === 0 ? (
              <EmptyState
                icon={Fuel}
                title="No system-wide stock summary available"
                description="Stock data will appear once verified stations report today's inventory."
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b border-slate-100 text-xs uppercase text-slate-500">
                      <th className="py-2.5 pr-4">Fuel Grade</th>
                      <th className="py-2.5 px-3">Available</th>
                      <th className="py-2.5 px-3">Low</th>
                      <th className="py-2.5 px-3">Out</th>
                      <th className="py-2.5 px-3">Unknown</th>
                      <th className="py-2.5 pl-3">Last Updated</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {gradeSummaries.map((row) => (
                      <tr key={row.fuel_grade || row.grade}>
                        <td className="py-3 pr-4 font-semibold text-slate-900">
                          {row.fuel_grade || row.grade}
                        </td>
                        <td className="py-3 px-3 text-emerald-700 font-medium">
                          {row.available_count ?? 0}
                        </td>
                        <td className="py-3 px-3 text-amber-700 font-medium">
                          {row.low_count ?? 0}
                        </td>
                        <td className="py-3 px-3 text-red-700 font-medium">
                          {row.out_count ?? 0}
                        </td>
                        <td className="py-3 px-3 text-slate-600">{row.unknown_count ?? 0}</td>
                        <td className="py-3 pl-3">
                          <StaleIndicator updatedAt={row.last_updated_at || row.updated_at} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <div className="grid gap-6 lg:grid-cols-2">
            {/* AI Station Recommendations */}
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="mb-4 flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Sparkles className="h-5 w-5 text-violet-600" aria-hidden="true" />
                  <h2 className="text-base font-semibold text-slate-900">
                    Recommended Stations
                  </h2>
                </div>
                <PredictionBadge />
              </div>

              {recommendations.length === 0 ? (
                <EmptyState
                  icon={MapPin}
                  title="No AI recommendations yet"
                  description="Check the Station Map to browse all verified fuel stations near you."
                />
              ) : (
                <div className="space-y-3">
                  {recommendations.map((rec) => (
                    <div
                      key={rec.station_id || rec.id}
                      className="rounded-xl border border-slate-100 bg-slate-50/70 p-4"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div>
                          <div className="flex items-center gap-2">
                            <h3 className="text-sm font-semibold text-slate-900">
                              {rec.station_name || rec.name}
                            </h3>
                            <PredictionBadge />
                          </div>
                          <p className="mt-0.5 text-xs text-slate-500">
                            {rec.reason || rec.prediction_reason || 'Optimal stock and distance match'}
                          </p>
                        </div>
                        <StatusBadge status={normalizeFuelStatus(rec.predicted_status || rec.status)} />
                      </div>
                      <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
                        <span className="inline-flex items-center gap-1">
                          <Star className="h-3.5 w-3.5 text-amber-500" />
                          {rec.rating ? Number(rec.rating).toFixed(1) : 'N/A'}
                          {rec.distance_km !== undefined && ` · ${Number(rec.distance_km).toFixed(1)} km`}
                        </span>
                        <StaleIndicator updatedAt={rec.last_updated_at || rec.updated_at} />
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>

            {/* AI-Based Refueling Reminders */}
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="mb-4 flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Bell className="h-5 w-5 text-violet-600" aria-hidden="true" />
                  <h2 className="text-base font-semibold text-slate-900">
                    Refueling Reminders
                  </h2>
                </div>
                <PredictionBadge />
              </div>

              {reminders.length === 0 ? (
                <EmptyState
                  icon={Car}
                  title="No active refueling reminders"
                  description="Register your vehicle and log fill-ups to receive AI refueling predictions."
                  action={
                    <Link
                      to="/customer/vehicles"
                      className="rounded-xl bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-700"
                    >
                      Manage Vehicles
                    </Link>
                  }
                />
              ) : (
                <div className="space-y-3">
                  {reminders.map((rem, idx) => (
                    <div
                      key={rem.id || idx}
                      className="rounded-xl border border-violet-100 bg-violet-50/40 p-4"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <p className="text-sm font-semibold text-slate-900">
                          {rem.vehicle_name || rem.vehicle_plate || 'Vehicle'} —{' '}
                          {rem.fuel_grade || 'Fuel'}
                        </p>
                        <PredictionBadge />
                      </div>
                      <p className="mt-1 text-xs text-slate-600">
                        {rem.message ||
                          `Predicted to need refueling in ${rem.predicted_days_left ?? '?'} day(s)`}
                      </p>
                      {rem.recommended_refuel_date && (
                        <p className="mt-1 text-xs font-medium text-violet-700">
                          Suggested date: {rem.recommended_refuel_date}
                        </p>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>
        </div>
      )}
    </DashboardLayout>
  );
}

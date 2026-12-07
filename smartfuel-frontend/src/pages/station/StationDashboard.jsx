import { useEffect, useState } from 'react';
import { AlertTriangle, ClipboardList, Fuel, Receipt, Sparkles } from 'lucide-react';
import DashboardLayout from '../../components/layout/DashboardLayout';
import StatCard from '../../components/common/StatCard';
import StatusBadge from '../../components/common/StatusBadge';
import PredictionBadge from '../../components/common/PredictionBadge';
import StaleIndicator from '../../components/common/StaleIndicator';
import AlertBanner from '../../components/common/AlertBanner';
import LoadingSpinner from '../../components/common/LoadingSpinner';
import EmptyState from '../../components/common/EmptyState';
import { STATION_NAV_ITEMS } from './stationNav';
import { stationService } from '../../services/stationService';
import { extractErrorMessage, formatCurrency, normalizeFuelStatus } from '../../utils/formatters';

export default function StationDashboard() {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [dashboard, setDashboard] = useState(null);
  const [inventory, setInventory] = useState([]);
  const [forecasts, setForecasts] = useState([]);
  const [alerts, setAlerts] = useState([]);

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      setError('');
      try {
        const [dashRes, invRes, forecastRes, alertsRes] = await Promise.all([
          stationService.getDashboard(),
          stationService.getInventory(),
          stationService.getDemandForecasts(),
          stationService.getStockOutAlerts(),
        ]);
        if (!active) return;
        setDashboard(dashRes);
        setInventory(Array.isArray(invRes) ? invRes : invRes?.inventory || []);
        setForecasts(Array.isArray(forecastRes) ? forecastRes : forecastRes?.forecasts || []);
        setAlerts(Array.isArray(alertsRes) ? alertsRes : alertsRes?.alerts || []);
      } catch (err) {
        if (active) setError(extractErrorMessage(err, 'Failed to load station dashboard.'));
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
      title={dashboard?.station_name || 'Station Manager Dashboard'}
      subtitle="Live stock status, AI demand forecasts, and stock-out risk alerts"
      navItems={STATION_NAV_ITEMS}
    >
      {error && (
        <AlertBanner type="error" message={error} onClose={() => setError('')} className="mb-6" />
      )}

      {loading ? (
        <LoadingSpinner label="Loading station overview..." />
      ) : (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard
              title="Station Status"
              value={dashboard?.verification_status || 'Verified'}
              subtitle={dashboard?.address || 'Station operational'}
              icon={Fuel}
              accent="emerald"
            />
            <StatCard
              title="Today's Sales"
              value={formatCurrency(dashboard?.today_sales_amount ?? 0)}
              subtitle={`${dashboard?.today_sales_liters ?? 0} L dispensed today`}
              icon={Receipt}
              accent="sky"
            />
            <StatCard
              title="Incoming Orders"
              value={dashboard?.pending_orders_count ?? 0}
              subtitle="Awaiting station action"
              icon={ClipboardList}
              accent="amber"
            />
            <StatCard
              title="Stock-Out Alerts"
              value={alerts.length}
              subtitle="AI-predicted depletion risk"
              icon={AlertTriangle}
              accent="red"
              badge={<PredictionBadge />}
            />
          </div>

          {/* Current Inventory */}
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="mb-4 text-base font-semibold text-slate-900">Current Fuel Stock</h2>
            {inventory.length === 0 ? (
              <EmptyState
                icon={Fuel}
                title="No inventory records"
                description="Update your fuel grades in the Fuel Inventory tab."
              />
            ) : (
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                {inventory.map((item) => {
                  const grade = item.fuel_grade || item.grade;
                  return (
                    <div
                      key={grade}
                      className="rounded-xl border border-slate-100 bg-slate-50 p-4"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-sm font-bold text-slate-900">{grade}</span>
                        <StatusBadge status={normalizeFuelStatus(item.status)} />
                      </div>
                      <p className="mt-2 text-2xl font-bold text-slate-900">
                        {item.quantity_liters ?? 0} L
                      </p>
                      <div className="mt-2">
                        <StaleIndicator updatedAt={item.updated_at || item.last_updated_at} />
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </section>

          <div className="grid gap-6 lg:grid-cols-2">
            {/* AI Demand Forecasts */}
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="mb-4 flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Sparkles className="h-5 w-5 text-violet-600" />
                  <h2 className="text-base font-semibold text-slate-900">AI Demand Forecasts</h2>
                </div>
                <PredictionBadge />
              </div>

              {forecasts.length === 0 ? (
                <p className="text-sm text-slate-500">
                  No demand forecasts available yet.
                </p>
              ) : (
                <div className="space-y-3">
                  {forecasts.map((fc, idx) => (
                    <div
                      key={fc.id || fc.fuel_grade || idx}
                      className="rounded-xl border border-violet-100 bg-violet-50/40 p-4"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-sm font-bold text-slate-900">
                          {fc.fuel_grade || fc.grade}
                        </span>
                        <PredictionBadge />
                      </div>
                      <p className="mt-1 text-xs text-slate-700">
                        Predicted demand ({fc.horizon || 'Next 24h'}):{' '}
                        <strong>{fc.predicted_demand_liters ?? fc.predicted_liters} L</strong>
                      </p>
                      {fc.confidence && (
                        <p className="mt-0.5 text-xs text-slate-500">
                          Confidence: {fc.confidence}
                        </p>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </section>

            {/* AI Stock-out Alerts */}
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="mb-4 flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <AlertTriangle className="h-5 w-5 text-amber-600" />
                  <h2 className="text-base font-semibold text-slate-900">Stock-Out Alerts</h2>
                </div>
                <PredictionBadge />
              </div>

              {alerts.length === 0 ? (
                <p className="text-sm text-slate-500">
                  No predicted stock-out alerts right now.
                </p>
              ) : (
                <div className="space-y-3">
                  {alerts.map((al, idx) => (
                    <div
                      key={al.id || idx}
                      className="rounded-xl border border-amber-200 bg-amber-50 p-4"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-sm font-bold text-amber-950">
                          {al.fuel_grade || al.grade}
                        </span>
                        <PredictionBadge />
                      </div>
                      <p className="mt-1 text-xs text-amber-900">
                        {al.message ||
                          `Estimated stock-out in ${al.predicted_hours_until_empty ?? '?'} hours`}
                      </p>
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

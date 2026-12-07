import { useCallback, useEffect, useState } from 'react';
import { CheckCircle2, MapPin, Package, Power, Truck } from 'lucide-react';
import DashboardLayout from '../../components/layout/DashboardLayout';
import StatCard from '../../components/common/StatCard';
import StatusBadge from '../../components/common/StatusBadge';
import AlertBanner from '../../components/common/AlertBanner';
import LoadingSpinner from '../../components/common/LoadingSpinner';
import EmptyState from '../../components/common/EmptyState';
import { DELIVERY_NAV_ITEMS } from './deliveryNav';
import { deliveryService } from '../../services/deliveryService';
import { DELIVERY_PARTNER_STATUS, ORDER_STATUS } from '../../utils/constants';
import { extractErrorMessage, formatCurrency } from '../../utils/formatters';

const NEXT_DELIVERY_STATUSES = [
  ORDER_STATUS.PICKED_UP,
  ORDER_STATUS.IN_TRANSIT,
  ORDER_STATUS.DELIVERED,
];

export default function DeliveryDashboard() {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [dashboard, setDashboard] = useState(null);
  const [activeDeliveries, setActiveDeliveries] = useState([]);
  const [togglingStatus, setTogglingStatus] = useState(false);
  const [updatingId, setUpdatingId] = useState(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [dashRes, activeRes] = await Promise.all([
        deliveryService.getDashboard(),
        deliveryService.getActiveDeliveries(),
      ]);
      setDashboard(dashRes);
      setActiveDeliveries(
        Array.isArray(activeRes) ? activeRes : activeRes?.deliveries || []
      );
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load delivery partner dashboard.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const currentStatus =
    dashboard?.availability_status || dashboard?.status || DELIVERY_PARTNER_STATUS.OFFLINE;
  const isAvailable =
    String(currentStatus).toLowerCase() === DELIVERY_PARTNER_STATUS.AVAILABLE.toLowerCase();

  const handleToggleStatus = async () => {
    const nextStatus = isAvailable
      ? DELIVERY_PARTNER_STATUS.OFFLINE
      : DELIVERY_PARTNER_STATUS.AVAILABLE;
    setTogglingStatus(true);
    setError('');
    setSuccess('');
    try {
      await deliveryService.updateAvailabilityStatus(nextStatus);
      setDashboard((prev) => ({
        ...prev,
        availability_status: nextStatus,
        status: nextStatus,
      }));
      setSuccess(`Status changed to ${nextStatus}.`);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to update availability status.'));
    } finally {
      setTogglingStatus(false);
    }
  };

  const handleUpdateDeliveryStatus = async (deliveryId, status) => {
    setUpdatingId(deliveryId);
    setError('');
    setSuccess('');
    try {
      await deliveryService.updateDeliveryStatus(deliveryId, status);
      setSuccess(`Delivery #${deliveryId} updated to ${status}.`);
      loadData();
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to update delivery status.'));
    } finally {
      setUpdatingId(null);
    }
  };

  return (
    <DashboardLayout
      title="Delivery Partner Dashboard"
      subtitle="Manage availability, inspect pickup & drop-off details, and update delivery status"
      navItems={DELIVERY_NAV_ITEMS}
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
        <LoadingSpinner label="Loading delivery dashboard..." />
      ) : (
        <div className="space-y-6">
          {/* Status Toggle Bar */}
          <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex items-center gap-3">
              <div
                className={`rounded-xl p-3 ${
                  isAvailable ? 'bg-emerald-50 text-emerald-600' : 'bg-slate-100 text-slate-500'
                }`}
              >
                <Power className="h-5 w-5" />
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <span className="text-sm font-semibold text-slate-900">
                    Current Availability:
                  </span>
                  <StatusBadge status={currentStatus} />
                </div>
                <p className="text-xs text-slate-500">
                  Switch to Available to receive and accept fuel delivery requests.
                </p>
              </div>
            </div>

            <button
              type="button"
              disabled={togglingStatus}
              onClick={handleToggleStatus}
              className={`rounded-xl px-4 py-2.5 text-sm font-semibold text-white transition disabled:opacity-60 ${
                isAvailable
                  ? 'bg-slate-700 hover:bg-slate-800'
                  : 'bg-emerald-600 hover:bg-emerald-700'
              }`}
            >
              {togglingStatus
                ? 'Updating...'
                : isAvailable
                ? 'Go Offline'
                : 'Set Available'}
            </button>
          </div>

          {/* KPIs */}
          <div className="grid gap-4 sm:grid-cols-3">
            <StatCard
              title="Active Deliveries"
              value={activeDeliveries.length}
              icon={Truck}
              accent="sky"
            />
            <StatCard
              title="Available Requests"
              value={dashboard?.available_requests_count ?? 0}
              icon={Package}
              accent="amber"
            />
            <StatCard
              title="Completed Deliveries"
              value={dashboard?.completed_deliveries_count ?? 0}
              icon={CheckCircle2}
              accent="emerald"
            />
          </div>

          {/* Active Deliveries */}
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="mb-4 text-base font-semibold text-slate-900">
              Active Assigned Deliveries
            </h2>

            {activeDeliveries.length === 0 ? (
              <EmptyState
                icon={Truck}
                title="No active deliveries"
                description="Accept a delivery request from the Available Requests tab to start."
              />
            ) : (
              <div className="space-y-4">
                {activeDeliveries.map((job) => (
                  <div
                    key={job.id}
                    className="rounded-xl border border-slate-200 bg-slate-50/50 p-4"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="text-sm font-bold text-slate-900">
                            Delivery #{job.id}
                          </span>
                          <StatusBadge status={job.status} />
                        </div>
                        <p className="mt-1 text-xs font-medium text-slate-700">
                          {job.fuel_grade} · {job.quantity_liters} L
                          {job.total_amount !== undefined &&
                            ` · Collect ${formatCurrency(job.total_amount)} (COD)`}
                        </p>
                      </div>
                    </div>

                    <div className="mt-3 grid gap-3 border-t border-slate-200/70 pt-3 text-xs sm:grid-cols-2">
                      <div className="rounded-lg bg-white p-3 ring-1 ring-slate-200/70">
                        <p className="font-semibold text-slate-500 uppercase text-[11px]">
                          Pickup Station
                        </p>
                        <p className="mt-1 font-bold text-slate-900">{job.station_name}</p>
                        <p className="mt-0.5 flex items-start gap-1 text-slate-600">
                          <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-600" />
                          <span>{job.station_address}</span>
                        </p>
                      </div>

                      <div className="rounded-lg bg-white p-3 ring-1 ring-slate-200/70">
                        <p className="font-semibold text-slate-500 uppercase text-[11px]">
                          Customer Drop-off
                        </p>
                        <p className="mt-1 font-bold text-slate-900">{job.customer_name}</p>
                        <p className="mt-0.5 text-slate-600">{job.delivery_address}</p>
                        {job.customer_phone && (
                          <p className="mt-0.5 text-slate-500">Phone: {job.customer_phone}</p>
                        )}
                      </div>
                    </div>

                    <div className="mt-3 flex flex-wrap items-center justify-end gap-2">
                      {NEXT_DELIVERY_STATUSES.map((st) => (
                        <button
                          key={st}
                          type="button"
                          disabled={updatingId === job.id || job.status === st}
                          onClick={() => handleUpdateDeliveryStatus(job.id, st)}
                          className={`rounded-xl px-3 py-1.5 text-xs font-semibold transition disabled:opacity-50 ${
                            st === ORDER_STATUS.DELIVERED
                              ? 'bg-emerald-600 text-white hover:bg-emerald-700'
                              : 'border border-slate-300 bg-white text-slate-700 hover:bg-slate-100'
                          }`}
                        >
                          Mark {st}
                        </button>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      )}
    </DashboardLayout>
  );
}

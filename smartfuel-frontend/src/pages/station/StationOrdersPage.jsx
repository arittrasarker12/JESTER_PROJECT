import { useCallback, useEffect, useState } from 'react';
import { Check, ClipboardList, PackageCheck, X } from 'lucide-react';
import DashboardLayout from '../../components/layout/DashboardLayout';
import StatusBadge from '../../components/common/StatusBadge';
import AlertBanner from '../../components/common/AlertBanner';
import LoadingSpinner from '../../components/common/LoadingSpinner';
import EmptyState from '../../components/common/EmptyState';
import { STATION_NAV_ITEMS } from './stationNav';
import { stationService } from '../../services/stationService';
import { ORDER_STATUS } from '../../utils/constants';
import { extractErrorMessage, formatCurrency, formatDateTime } from '../../utils/formatters';

export default function StationOrdersPage() {
  const [orders, setOrders] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [busyId, setBusyId] = useState(null);

  const loadOrders = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await stationService.getIncomingOrders();
      setOrders(Array.isArray(res) ? res : res?.orders || []);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load incoming orders.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadOrders();
  }, [loadOrders]);

  const handleAction = async (orderId, actionFn, successMsg) => {
    setBusyId(orderId);
    setError('');
    setSuccess('');
    try {
      await actionFn(orderId);
      setSuccess(successMsg);
      loadOrders();
    } catch (err) {
      setError(extractErrorMessage(err, 'Order action failed.'));
    } finally {
      setBusyId(null);
    }
  };

  return (
    <DashboardLayout
      title="Incoming Delivery Orders"
      subtitle="Accept or reject delivery requests and mark orders Ready for Pickup"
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
        <LoadingSpinner label="Loading incoming orders..." />
      ) : orders.length === 0 ? (
        <EmptyState
          icon={ClipboardList}
          title="No incoming orders"
          description="New customer fuel delivery orders assigned to your station will appear here."
        />
      ) : (
        <div className="space-y-4">
          {orders.map((order) => {
            const st = String(order.status || '').toLowerCase();
            const isPending = st === ORDER_STATUS.PENDING.toLowerCase();
            const isAccepted = st === ORDER_STATUS.ACCEPTED.toLowerCase();

            return (
              <div
                key={order.id}
                className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <h3 className="text-base font-bold text-slate-900">Order #{order.id}</h3>
                      <StatusBadge status={order.status} />
                    </div>
                    <p className="mt-1 text-xs text-slate-500">
                      Customer: <strong className="text-slate-700">{order.customer_name}</strong> ·{' '}
                      {formatDateTime(order.created_at)}
                    </p>
                    <p className="mt-1 text-xs text-slate-600">
                      Delivery Address: {order.delivery_address}
                    </p>
                  </div>

                  <div className="text-right">
                    <p className="text-sm font-bold text-slate-900">
                      {order.fuel_grade} · {order.quantity_liters} L
                    </p>
                    {order.total_amount !== undefined && (
                      <p className="text-xs font-medium text-emerald-700">
                        {formatCurrency(order.total_amount)} (COD)
                      </p>
                    )}
                  </div>
                </div>

                {(isPending || isAccepted) && (
                  <div className="mt-4 flex flex-wrap justify-end gap-2 border-t border-slate-100 pt-3">
                    {isPending && (
                      <>
                        <button
                          type="button"
                          disabled={busyId === order.id}
                          onClick={() =>
                            handleAction(
                              order.id,
                              (id) => stationService.rejectOrder(id, 'Rejected by station manager'),
                              `Order #${order.id} rejected.`
                            )
                          }
                          className="inline-flex items-center gap-1.5 rounded-xl border border-red-200 bg-red-50 px-3.5 py-2 text-xs font-semibold text-red-700 hover:bg-red-100 disabled:opacity-60"
                        >
                          <X className="h-4 w-4" />
                          <span>Reject</span>
                        </button>
                        <button
                          type="button"
                          disabled={busyId === order.id}
                          onClick={() =>
                            handleAction(
                              order.id,
                              (id) => stationService.acceptOrder(id),
                              `Order #${order.id} accepted.`
                            )
                          }
                          className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
                        >
                          <Check className="h-4 w-4" />
                          <span>Accept Order</span>
                        </button>
                      </>
                    )}

                    {isAccepted && (
                      <button
                        type="button"
                        disabled={busyId === order.id}
                        onClick={() =>
                          handleAction(
                            order.id,
                            (id) => stationService.markOrderReady(id),
                            `Order #${order.id} marked Ready for Pickup.`
                          )
                        }
                        className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
                      >
                        <PackageCheck className="h-4 w-4" />
                        <span>Mark Ready for Pickup</span>
                      </button>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </DashboardLayout>
  );
}

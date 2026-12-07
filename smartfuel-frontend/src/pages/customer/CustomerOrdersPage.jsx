import { useCallback, useEffect, useState } from 'react';
import { PackageCheck, ShoppingBag, XCircle } from 'lucide-react';
import DashboardLayout from '../../components/layout/DashboardLayout';
import StatusBadge from '../../components/common/StatusBadge';
import AlertBanner from '../../components/common/AlertBanner';
import LoadingSpinner from '../../components/common/LoadingSpinner';
import EmptyState from '../../components/common/EmptyState';
import { CUSTOMER_NAV_ITEMS } from './customerNav';
import { customerService } from '../../services/customerService';
import { FUEL_GRADES, ORDER_STATUS } from '../../utils/constants';
import { extractErrorMessage, formatCurrency, formatDateTime } from '../../utils/formatters';

const CANCELLABLE_STATUSES = [ORDER_STATUS.PENDING.toLowerCase(), ORDER_STATUS.ACCEPTED.toLowerCase()];

export default function CustomerOrdersPage() {
  const [orders, setOrders] = useState([]);
  const [stations, setStations] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const [form, setForm] = useState({
    station_id: '',
    fuel_grade: FUEL_GRADES[0],
    quantity_liters: '10',
    delivery_address: '',
    notes: '',
  });
  const [submitting, setSubmitting] = useState(false);
  const [cancellingId, setCancellingId] = useState(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [ordersRes, stationsRes] = await Promise.all([
        customerService.getOrders(),
        customerService.getVerifiedStations(),
      ]);
      const orderList = Array.isArray(ordersRes) ? ordersRes : ordersRes?.orders || [];
      const stationList = Array.isArray(stationsRes)
        ? stationsRes
        : stationsRes?.stations || [];
      setOrders(orderList);
      setStations(stationList);
      if (stationList.length > 0 && !form.station_id) {
        setForm((prev) => ({ ...prev, station_id: String(stationList[0].id) }));
      }
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load orders.'));
    } finally {
      setLoading(false);
    }
  }, [form.station_id]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handlePlaceOrder = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setError('');
    setSuccess('');
    try {
      await customerService.placeDeliveryOrder({
        station_id: form.station_id,
        fuel_grade: form.fuel_grade,
        quantity_liters: Number(form.quantity_liters),
        delivery_address: form.delivery_address.trim(),
        notes: form.notes.trim(),
        payment_method: 'cash_on_delivery',
      });
      setSuccess('Fuel delivery order placed successfully (Cash on Delivery).');
      setForm((prev) => ({ ...prev, quantity_liters: '10', delivery_address: '', notes: '' }));
      loadData();
    } catch (err) {
      setError(extractErrorMessage(err, 'Could not place fuel delivery order.'));
    } finally {
      setSubmitting(false);
    }
  };

  const handleCancelOrder = async (orderId) => {
    setCancellingId(orderId);
    setError('');
    setSuccess('');
    try {
      await customerService.cancelOrder(orderId, 'Cancelled by customer');
      setSuccess(`Order #${orderId} has been cancelled.`);
      loadData();
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to cancel order.'));
    } finally {
      setCancellingId(null);
    }
  };

  return (
    <DashboardLayout
      title="Fuel Delivery Orders"
      subtitle="Place new fuel delivery requests (Cash on Delivery) and track order progress"
      navItems={CUSTOMER_NAV_ITEMS}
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
        <LoadingSpinner label="Loading orders..." />
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          {/* Place Order Form */}
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-1">
            <div className="mb-4 flex items-center gap-2">
              <ShoppingBag className="h-5 w-5 text-emerald-600" />
              <h2 className="text-base font-semibold text-slate-900">Place Delivery Order</h2>
            </div>
            <div className="mb-4 rounded-xl bg-slate-50 px-3 py-2 text-xs text-slate-600">
              Settlement: <strong className="text-slate-900">Cash on Delivery</strong>. No online payment required.
            </div>

            <form onSubmit={handlePlaceOrder} className="space-y-3">
              <div>
                <label htmlFor="ord-station" className="block text-xs font-semibold text-slate-700">
                  Verified Station
                </label>
                <select
                  id="ord-station"
                  required
                  value={form.station_id}
                  onChange={(e) => setForm((p) => ({ ...p, station_id: e.target.value }))}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                >
                  {stations.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label htmlFor="ord-grade" className="block text-xs font-semibold text-slate-700">
                    Fuel Grade
                  </label>
                  <select
                    id="ord-grade"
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
                  <label htmlFor="ord-qty" className="block text-xs font-semibold text-slate-700">
                    Liters
                  </label>
                  <input
                    id="ord-qty"
                    type="number"
                    min="1"
                    step="0.5"
                    required
                    value={form.quantity_liters}
                    onChange={(e) => setForm((p) => ({ ...p, quantity_liters: e.target.value }))}
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
              </div>

              <div>
                <label htmlFor="ord-addr" className="block text-xs font-semibold text-slate-700">
                  Delivery Address
                </label>
                <input
                  id="ord-addr"
                  type="text"
                  required
                  value={form.delivery_address}
                  onChange={(e) => setForm((p) => ({ ...p, delivery_address: e.target.value }))}
                  placeholder="Street, Area, City"
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>

              <div>
                <label htmlFor="ord-notes" className="block text-xs font-semibold text-slate-700">
                  Notes (Optional)
                </label>
                <textarea
                  id="ord-notes"
                  rows={2}
                  value={form.notes}
                  onChange={(e) => setForm((p) => ({ ...p, notes: e.target.value }))}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>

              <button
                type="submit"
                disabled={submitting || stations.length === 0}
                className="w-full rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
              >
                {submitting ? 'Placing order...' : 'Submit Delivery Order'}
              </button>
            </form>
          </section>

          {/* Order Tracking & Cancellation */}
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-2">
            <div className="mb-4 flex items-center gap-2">
              <PackageCheck className="h-5 w-5 text-emerald-600" />
              <h2 className="text-base font-semibold text-slate-900">Order Tracking &amp; History</h2>
            </div>

            {orders.length === 0 ? (
              <EmptyState
                icon={ShoppingBag}
                title="No delivery orders yet"
                description="Your fuel delivery orders and status updates will appear here."
              />
            ) : (
              <div className="space-y-3">
                {orders.map((order) => {
                  const canCancel = CANCELLABLE_STATUSES.includes(
                    String(order.status || '').toLowerCase()
                  );
                  return (
                    <div
                      key={order.id}
                      className="rounded-xl border border-slate-200 p-4 transition hover:border-slate-300"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div>
                          <div className="flex items-center gap-2">
                            <span className="text-sm font-bold text-slate-900">
                              Order #{order.id}
                            </span>
                            <StatusBadge status={order.status} />
                          </div>
                          <p className="mt-0.5 text-xs text-slate-500">
                            Station: <strong className="text-slate-700">{order.station_name}</strong> ·{' '}
                            {formatDateTime(order.created_at)}
                          </p>
                        </div>

                        <div className="text-right">
                          <p className="text-sm font-bold text-slate-900">
                            {order.total_amount !== undefined
                              ? formatCurrency(order.total_amount)
                              : `${order.quantity_liters} L`}
                          </p>
                          <p className="text-xs text-slate-500">Cash on Delivery</p>
                        </div>
                      </div>

                      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3 text-xs text-slate-600">
                        <div>
                          <span className="font-semibold text-slate-800">{order.fuel_grade}</span> ·{' '}
                          {order.quantity_liters} L &rarr; {order.delivery_address}
                        </div>
                        {canCancel && (
                          <button
                            type="button"
                            disabled={cancellingId === order.id}
                            onClick={() => handleCancelOrder(order.id)}
                            className="inline-flex items-center gap-1 rounded-lg border border-red-200 bg-red-50 px-2.5 py-1 text-xs font-semibold text-red-700 hover:bg-red-100 disabled:opacity-60"
                          >
                            <XCircle className="h-3.5 w-3.5" />
                            <span>
                              {cancellingId === order.id ? 'Cancelling...' : 'Cancel Order'}
                            </span>
                          </button>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </section>
        </div>
      )}
    </DashboardLayout>
  );
}

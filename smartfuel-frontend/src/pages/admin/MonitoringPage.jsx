import { useCallback, useEffect, useState } from 'react';
import { Activity } from 'lucide-react';
import DashboardLayout from '../../components/layout/DashboardLayout';
import StatusBadge from '../../components/common/StatusBadge';
import AlertBanner from '../../components/common/AlertBanner';
import LoadingSpinner from '../../components/common/LoadingSpinner';
import EmptyState from '../../components/common/EmptyState';
import { ADMIN_NAV_ITEMS } from './adminNav';
import { adminService } from '../../services/adminService';
import { ORDER_STATUS } from '../../utils/constants';
import { extractErrorMessage, formatCurrency, formatDateTime } from '../../utils/formatters';

export default function MonitoringPage() {
  const [orders, setOrders] = useState([]);
  const [statusFilter, setStatusFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadOrders = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await adminService.getMonitoringData(
        statusFilter ? { status: statusFilter } : {}
      );
      setOrders(Array.isArray(res) ? res : res?.orders || []);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load orders and deliveries.'));
    } finally {
      setLoading(false);
    }
  }, [statusFilter]);

  useEffect(() => {
    loadOrders();
  }, [loadOrders]);

  return (
    <DashboardLayout
      title="Orders & Deliveries Monitoring"
      subtitle="Monitor system-wide fuel delivery orders and partner fulfillment status"
      navItems={ADMIN_NAV_ITEMS}
    >
      {error && (
        <AlertBanner type="error" message={error} onClose={() => setError('')} className="mb-4" />
      )}

      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-slate-600">
          Showing <strong>{orders.length}</strong> order(s)
        </p>
        <select
          aria-label="Filter orders by status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
        >
          <option value="">All Order Statuses</option>
          {Object.values(ORDER_STATUS).map((st) => (
            <option key={st} value={st}>
              {st}
            </option>
          ))}
        </select>
      </div>

      {loading ? (
        <LoadingSpinner label="Loading platform orders..." />
      ) : orders.length === 0 ? (
        <EmptyState
          icon={Activity}
          title="No orders found"
          description="Platform orders and deliveries matching the selected filter will appear here."
        />
      ) : (
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-100 text-xs uppercase text-slate-500">
                  <th className="py-2.5 pr-4">Order</th>
                  <th className="py-2.5 px-3">Customer</th>
                  <th className="py-2.5 px-3">Station</th>
                  <th className="py-2.5 px-3">Delivery Partner</th>
                  <th className="py-2.5 px-3">Fuel</th>
                  <th className="py-2.5 px-3">Status</th>
                  <th className="py-2.5 pl-3">Created</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {orders.map((ord) => (
                  <tr key={ord.id}>
                    <td className="py-3 pr-4 font-semibold text-slate-900">#{ord.id}</td>
                    <td className="py-3 px-3">{ord.customer_name || ord.customer_id}</td>
                    <td className="py-3 px-3">{ord.station_name || ord.station_id}</td>
                    <td className="py-3 px-3 text-slate-600">
                      {ord.delivery_partner_name || 'Unassigned'}
                    </td>
                    <td className="py-3 px-3">
                      {ord.fuel_grade} · {ord.quantity_liters} L
                      {ord.total_amount !== undefined && ` (${formatCurrency(ord.total_amount)})`}
                    </td>
                    <td className="py-3 px-3">
                      <StatusBadge status={ord.status} />
                    </td>
                    <td className="py-3 pl-3 text-xs text-slate-500">
                      {formatDateTime(ord.created_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </DashboardLayout>
  );
}

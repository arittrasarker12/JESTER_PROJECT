import { useEffect, useState } from 'react';
import { History } from 'lucide-react';
import DashboardLayout from '../../components/layout/DashboardLayout';
import StatusBadge from '../../components/common/StatusBadge';
import AlertBanner from '../../components/common/AlertBanner';
import LoadingSpinner from '../../components/common/LoadingSpinner';
import EmptyState from '../../components/common/EmptyState';
import { DELIVERY_NAV_ITEMS } from './deliveryNav';
import { deliveryService } from '../../services/deliveryService';
import { extractErrorMessage, formatCurrency, formatDateTime } from '../../utils/formatters';

export default function DeliveryHistoryPage() {
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      setError('');
      try {
        const res = await deliveryService.getDeliveryHistory();
        if (active) {
          setHistory(Array.isArray(res) ? res : res?.history || res?.deliveries || []);
        }
      } catch (err) {
        if (active) setError(extractErrorMessage(err, 'Failed to load delivery history.'));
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
      title="Delivery History"
      subtitle="Completed and past fuel deliveries"
      navItems={DELIVERY_NAV_ITEMS}
    >
      {error && (
        <AlertBanner type="error" message={error} onClose={() => setError('')} className="mb-4" />
      )}

      {loading ? (
        <LoadingSpinner label="Loading delivery history..." />
      ) : history.length === 0 ? (
        <EmptyState
          icon={History}
          title="No delivery history yet"
          description="Completed fuel deliveries will appear in this log."
        />
      ) : (
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-100 text-xs uppercase text-slate-500">
                  <th className="py-2.5 pr-4">Delivery</th>
                  <th className="py-2.5 px-3">Pickup Station</th>
                  <th className="py-2.5 px-3">Drop-off Address</th>
                  <th className="py-2.5 px-3">Fuel</th>
                  <th className="py-2.5 px-3">Status</th>
                  <th className="py-2.5 pl-3">Completed</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {history.map((item) => (
                  <tr key={item.id}>
                    <td className="py-3 pr-4 font-semibold text-slate-900">#{item.id}</td>
                    <td className="py-3 px-3">{item.station_name}</td>
                    <td className="py-3 px-3 text-xs text-slate-600">{item.delivery_address}</td>
                    <td className="py-3 px-3">
                      {item.fuel_grade} ({item.quantity_liters} L)
                      {item.total_amount !== undefined && ` · ${formatCurrency(item.total_amount)}`}
                    </td>
                    <td className="py-3 px-3">
                      <StatusBadge status={item.status} />
                    </td>
                    <td className="py-3 pl-3 text-xs text-slate-500">
                      {formatDateTime(item.delivered_at || item.updated_at)}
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

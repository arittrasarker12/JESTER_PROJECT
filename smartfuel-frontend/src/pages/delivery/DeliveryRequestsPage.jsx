import { useCallback, useEffect, useState } from 'react';
import { Check, MapPin, PackagePlus } from 'lucide-react';
import DashboardLayout from '../../components/layout/DashboardLayout';
import StatusBadge from '../../components/common/StatusBadge';
import AlertBanner from '../../components/common/AlertBanner';
import LoadingSpinner from '../../components/common/LoadingSpinner';
import EmptyState from '../../components/common/EmptyState';
import { DELIVERY_NAV_ITEMS } from './deliveryNav';
import { deliveryService } from '../../services/deliveryService';
import { extractErrorMessage, formatCurrency } from '../../utils/formatters';

export default function DeliveryRequestsPage() {
  const [requests, setRequests] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [acceptingId, setAcceptingId] = useState(null);

  const loadRequests = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await deliveryService.getAvailableRequests();
      setRequests(Array.isArray(res) ? res : res?.requests || []);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load available delivery requests.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadRequests();
  }, [loadRequests]);

  const handleAccept = async (deliveryId) => {
    setAcceptingId(deliveryId);
    setError('');
    setSuccess('');
    try {
      await deliveryService.acceptRequest(deliveryId);
      setSuccess(`Accepted delivery request #${deliveryId}. View it on your Dashboard.`);
      loadRequests();
    } catch (err) {
      setError(extractErrorMessage(err, 'Could not accept delivery request.'));
    } finally {
      setAcceptingId(null);
    }
  };

  return (
    <DashboardLayout
      title="Available Delivery Requests"
      subtitle="Review pickup stations and drop-off locations, then accept ready fuel orders"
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
        <LoadingSpinner label="Checking available delivery requests..." />
      ) : requests.length === 0 ? (
        <EmptyState
          icon={PackagePlus}
          title="No available delivery requests"
          description="Ready-for-pickup fuel orders from verified stations will appear here."
        />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {requests.map((req) => (
            <div
              key={req.id}
              className="flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-bold text-slate-900">Request #{req.id}</span>
                      <StatusBadge status={req.status || 'Ready for Pickup'} />
                    </div>
                    <p className="mt-1 text-xs font-medium text-slate-700">
                      {req.fuel_grade} · {req.quantity_liters} L
                    </p>
                  </div>
                  {req.delivery_fee !== undefined && (
                    <span className="rounded-lg bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-700">
                      Fee: {formatCurrency(req.delivery_fee)}
                    </span>
                  )}
                </div>

                <div className="mt-4 space-y-2 border-t border-slate-100 pt-3 text-xs text-slate-600">
                  <p className="flex items-start gap-1.5">
                    <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-600" />
                    <span>
                      <strong>Pickup:</strong> {req.station_name} ({req.station_address})
                    </span>
                  </p>
                  <p className="flex items-start gap-1.5">
                    <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-sky-600" />
                    <span>
                      <strong>Drop-off:</strong> {req.delivery_address}
                    </span>
                  </p>
                </div>
              </div>

              <button
                type="button"
                disabled={acceptingId === req.id}
                onClick={() => handleAccept(req.id)}
                className="mt-4 flex w-full items-center justify-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
              >
                <Check className="h-4 w-4" />
                <span>{acceptingId === req.id ? 'Accepting...' : 'Accept Delivery Request'}</span>
              </button>
            </div>
          ))}
        </div>
      )}
    </DashboardLayout>
  );
}

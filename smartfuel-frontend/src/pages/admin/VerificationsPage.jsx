import { useCallback, useEffect, useState } from 'react';
import { Building2, Check, Truck, X } from 'lucide-react';
import DashboardLayout from '../../components/layout/DashboardLayout';
import StatusBadge from '../../components/common/StatusBadge';
import AlertBanner from '../../components/common/AlertBanner';
import LoadingSpinner from '../../components/common/LoadingSpinner';
import EmptyState from '../../components/common/EmptyState';
import { ADMIN_NAV_ITEMS } from './adminNav';
import { adminService } from '../../services/adminService';
import { VERIFICATION_STATUS } from '../../utils/constants';
import { extractErrorMessage } from '../../utils/formatters';

export default function VerificationsPage() {
  const [activeTab, setActiveTab] = useState('stations');
  const [statusFilter, setStatusFilter] = useState('');
  const [stations, setStations] = useState([]);
  const [partners, setPartners] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [busyKey, setBusyKey] = useState('');

  const loadData = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [stationsRes, partnersRes] = await Promise.all([
        adminService.getStationRegistrations(statusFilter),
        adminService.getDeliveryPartners(statusFilter),
      ]);
      setStations(Array.isArray(stationsRes) ? stationsRes : stationsRes?.stations || []);
      setPartners(Array.isArray(partnersRes) ? partnersRes : partnersRes?.partners || []);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load verification records.'));
    } finally {
      setLoading(false);
    }
  }, [statusFilter]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleStationDecision = async (stationId, approve) => {
    setBusyKey(`station-${stationId}`);
    setError('');
    setSuccess('');
    try {
      if (approve) {
        await adminService.verifyStation(stationId);
        setSuccess(`Station #${stationId} verified.`);
      } else {
        await adminService.rejectStation(stationId, 'Rejected by admin');
        setSuccess(`Station #${stationId} rejected.`);
      }
      loadData();
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to update station verification.'));
    } finally {
      setBusyKey('');
    }
  };

  const handlePartnerDecision = async (partnerId, approve) => {
    setBusyKey(`partner-${partnerId}`);
    setError('');
    setSuccess('');
    try {
      if (approve) {
        await adminService.verifyDeliveryPartner(partnerId);
        setSuccess(`Delivery partner #${partnerId} verified.`);
      } else {
        await adminService.rejectDeliveryPartner(partnerId, 'Rejected by admin');
        setSuccess(`Delivery partner #${partnerId} rejected.`);
      }
      loadData();
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to update delivery partner verification.'));
    } finally {
      setBusyKey('');
    }
  };

  return (
    <DashboardLayout
      title="Station & Partner Verifications"
      subtitle="Approve or reject station registrations and delivery partner applications"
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

      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex rounded-xl bg-slate-200/70 p-1">
          <button
            type="button"
            onClick={() => setActiveTab('stations')}
            className={`flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold transition ${
              activeTab === 'stations'
                ? 'bg-white text-slate-900 shadow-sm'
                : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <Building2 className="h-4 w-4" />
            <span>Stations ({stations.length})</span>
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('partners')}
            className={`flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold transition ${
              activeTab === 'partners'
                ? 'bg-white text-slate-900 shadow-sm'
                : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <Truck className="h-4 w-4" />
            <span>Delivery Partners ({partners.length})</span>
          </button>
        </div>

        <select
          aria-label="Filter by verification status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
        >
          <option value="">All Statuses</option>
          {Object.values(VERIFICATION_STATUS).map((st) => (
            <option key={st} value={st}>
              {st}
            </option>
          ))}
        </select>
      </div>

      {loading ? (
        <LoadingSpinner label="Loading verification requests..." />
      ) : activeTab === 'stations' ? (
        stations.length === 0 ? (
          <EmptyState
            icon={Building2}
            title="No station registrations"
            description="Station verification requests will appear here."
          />
        ) : (
          <div className="space-y-3">
            {stations.map((st) => {
              const isPending =
                String(st.verification_status || st.status || '').toLowerCase() === 'pending';
              return (
                <div
                  key={st.id}
                  className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
                >
                  <div>
                    <div className="flex items-center gap-2">
                      <h3 className="text-base font-bold text-slate-900">{st.name}</h3>
                      <StatusBadge status={st.verification_status || st.status} />
                    </div>
                    <p className="mt-1 text-xs text-slate-600">{st.address}</p>
                    <p className="mt-0.5 text-xs text-slate-500">
                      License: {st.license_number} · Manager: {st.manager_name || st.manager_email}
                    </p>
                  </div>

                  {isPending && (
                    <div className="flex gap-2">
                      <button
                        type="button"
                        disabled={busyKey === `station-${st.id}`}
                        onClick={() => handleStationDecision(st.id, false)}
                        className="inline-flex items-center gap-1 rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs font-semibold text-red-700 hover:bg-red-100 disabled:opacity-60"
                      >
                        <X className="h-4 w-4" /> Reject
                      </button>
                      <button
                        type="button"
                        disabled={busyKey === `station-${st.id}`}
                        onClick={() => handleStationDecision(st.id, true)}
                        className="inline-flex items-center gap-1 rounded-xl bg-emerald-600 px-3 py-2 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
                      >
                        <Check className="h-4 w-4" /> Verify Station
                      </button>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )
      ) : partners.length === 0 ? (
        <EmptyState
          icon={Truck}
          title="No delivery partner applications"
          description="Delivery partner verification requests will appear here."
        />
      ) : (
        <div className="space-y-3">
          {partners.map((p) => {
            const isPending =
              String(p.verification_status || p.status || '').toLowerCase() === 'pending';
            return (
              <div
                key={p.id}
                className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
              >
                <div>
                  <div className="flex items-center gap-2">
                    <h3 className="text-base font-bold text-slate-900">
                      {p.full_name || p.name}
                    </h3>
                    <StatusBadge status={p.verification_status || p.status} />
                  </div>
                  <p className="mt-1 text-xs text-slate-600">
                    {p.email} · {p.phone}
                  </p>
                  <p className="mt-0.5 text-xs text-slate-500">
                    Vehicle: {p.vehicle_type} ({p.vehicle_number}) · License: {p.driving_license}
                  </p>
                </div>

                {isPending && (
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={busyKey === `partner-${p.id}`}
                      onClick={() => handlePartnerDecision(p.id, false)}
                      className="inline-flex items-center gap-1 rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs font-semibold text-red-700 hover:bg-red-100 disabled:opacity-60"
                    >
                      <X className="h-4 w-4" /> Reject
                    </button>
                    <button
                      type="button"
                      disabled={busyKey === `partner-${p.id}`}
                      onClick={() => handlePartnerDecision(p.id, true)}
                      className="inline-flex items-center gap-1 rounded-xl bg-emerald-600 px-3 py-2 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
                    >
                      <Check className="h-4 w-4" /> Verify Partner
                    </button>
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

import { useCallback, useEffect, useMemo, useState } from 'react';
import { LocateFixed, MapPin, Star } from 'lucide-react';
import DashboardLayout from '../../components/layout/DashboardLayout';
import StationMap from '../../components/map/StationMap';
import StatusBadge from '../../components/common/StatusBadge';
import StaleIndicator from '../../components/common/StaleIndicator';
import AlertBanner from '../../components/common/AlertBanner';
import LoadingSpinner from '../../components/common/LoadingSpinner';
import Modal from '../../components/common/Modal';
import EmptyState from '../../components/common/EmptyState';
import { CUSTOMER_NAV_ITEMS } from './customerNav';
import { customerService } from '../../services/customerService';
import { FUEL_GRADES } from '../../utils/constants';
import {
  calculateDistanceKm,
  extractErrorMessage,
  formatCurrency,
  normalizeFuelStatus,
} from '../../utils/formatters';

export default function StationExplorerPage() {
  const [stations, setStations] = useState([]);
  const [officialPrices, setOfficialPrices] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const [selectedGrade, setSelectedGrade] = useState('');
  const [maxDistanceKm, setMaxDistanceKm] = useState('25');
  const [userLocation, setUserLocation] = useState(null);

  // Order modal state (Cash on Delivery only - no online payment)
  const [orderStation, setOrderStation] = useState(null);
  const [orderForm, setOrderForm] = useState({
    fuel_grade: FUEL_GRADES[0],
    quantity_liters: '10',
    delivery_address: '',
    notes: '',
  });
  const [submittingOrder, setSubmittingOrder] = useState(false);

  // Rating modal state
  const [rateStation, setRateStation] = useState(null);
  const [ratingForm, setRatingForm] = useState({ rating: 5, comment: '' });
  const [submittingRating, setSubmittingRating] = useState(false);

  const loadStations = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const params = {};
      if (selectedGrade) params.fuel_grade = selectedGrade;
      if (maxDistanceKm) params.max_distance_km = Number(maxDistanceKm);
      if (userLocation) {
        params.lat = userLocation.lat;
        params.lng = userLocation.lng;
      }

      const [stationsRes, pricesRes] = await Promise.all([
        customerService.getVerifiedStations(params),
        customerService.getOfficialPrices(),
      ]);
      setStations(Array.isArray(stationsRes) ? stationsRes : stationsRes?.stations || []);
      setOfficialPrices(Array.isArray(pricesRes) ? pricesRes : pricesRes?.prices || []);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load verified stations.'));
    } finally {
      setLoading(false);
    }
  }, [selectedGrade, maxDistanceKm, userLocation]);

  useEffect(() => {
    loadStations();
  }, [loadStations]);

  const handleUseMyLocation = () => {
    if (!navigator.geolocation) {
      setError('Geolocation is not supported by your browser.');
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setUserLocation({ lat: pos.coords.latitude, lng: pos.coords.longitude });
        setSuccess('Location updated for distance filtering.');
      },
      () => {
        setError('Could not access browser location. Showing all distances.');
      }
    );
  };

  const priceMap = useMemo(
    () =>
      Object.fromEntries(
        officialPrices.map((p) => [p.fuel_grade || p.grade, p.price_per_liter ?? p.price])
      ),
    [officialPrices]
  );

  // Client-side enrichment & filter safeguard in addition to backend query params
  const filteredStations = useMemo(() => {
    const maxKm = Number(maxDistanceKm);
    return stations
      .map((s) => {
        const computedDist =
          s.distance_km ??
          (userLocation
            ? calculateDistanceKm(userLocation.lat, userLocation.lng, s.latitude, s.longitude)
            : null);
        return { ...s, distance_km: computedDist };
      })
      .filter((s) => {
        if (selectedGrade) {
          const fuels = s.fuels || s.inventory || [];
          const hasGrade = fuels.some(
            (f) => String(f.fuel_grade || f.grade).toLowerCase() === selectedGrade.toLowerCase()
          );
          if (!hasGrade) return false;
        }
        if (maxKm > 0 && s.distance_km !== null && s.distance_km !== undefined) {
          if (Number(s.distance_km) > maxKm) return false;
        }
        return true;
      });
  }, [stations, selectedGrade, maxDistanceKm, userLocation]);

  const handlePlaceOrder = async (e) => {
    e.preventDefault();
    if (!orderStation) return;
    setSubmittingOrder(true);
    setError('');
    setSuccess('');
    try {
      await customerService.placeDeliveryOrder({
        station_id: orderStation.id,
        fuel_grade: orderForm.fuel_grade,
        quantity_liters: Number(orderForm.quantity_liters),
        delivery_address: orderForm.delivery_address.trim(),
        notes: orderForm.notes.trim(),
        payment_method: 'cash_on_delivery',
      });
      setSuccess(`Delivery order placed with ${orderStation.name} (Cash on Delivery).`);
      setOrderStation(null);
      setOrderForm({
        fuel_grade: FUEL_GRADES[0],
        quantity_liters: '10',
        delivery_address: '',
        notes: '',
      });
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to place delivery order.'));
    } finally {
      setSubmittingOrder(false);
    }
  };

  const handleSubmitRating = async (e) => {
    e.preventDefault();
    if (!rateStation) return;
    setSubmittingRating(true);
    setError('');
    setSuccess('');
    try {
      await customerService.rateStation(rateStation.id, {
        rating: Number(ratingForm.rating),
        comment: ratingForm.comment.trim(),
      });
      setSuccess(`Submitted ${ratingForm.rating}-star rating for ${rateStation.name}.`);
      setRateStation(null);
      setRatingForm({ rating: 5, comment: '' });
      loadStations();
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to submit station rating.'));
    } finally {
      setSubmittingRating(false);
    }
  };

  return (
    <DashboardLayout
      title="Station Map & Availability"
      subtitle="Filter verified stations by fuel grade and distance, inspect stock freshness, order delivery, or rate"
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

      {/* Filters */}
      <div className="mb-6 grid gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:grid-cols-2 lg:grid-cols-4">
        <div>
          <label htmlFor="filter-grade" className="block text-xs font-semibold text-slate-600">
            Fuel Grade
          </label>
          <select
            id="filter-grade"
            value={selectedGrade}
            onChange={(e) => setSelectedGrade(e.target.value)}
            className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
          >
            <option value="">All Fuel Grades</option>
            {FUEL_GRADES.map((g) => (
              <option key={g} value={g}>
                {g}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor="filter-distance" className="block text-xs font-semibold text-slate-600">
            Max Distance (km)
          </label>
          <select
            id="filter-distance"
            value={maxDistanceKm}
            onChange={(e) => setMaxDistanceKm(e.target.value)}
            className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
          >
            <option value="5">Within 5 km</option>
            <option value="10">Within 10 km</option>
            <option value="25">Within 25 km</option>
            <option value="50">Within 50 km</option>
            <option value="0">Any distance</option>
          </select>
        </div>

        <div className="flex items-end">
          <button
            type="button"
            onClick={handleUseMyLocation}
            className="flex w-full items-center justify-center gap-2 rounded-xl border border-slate-300 bg-slate-50 px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100"
          >
            <LocateFixed className="h-4 w-4 text-emerald-600" />
            <span>Use My Location</span>
          </button>
        </div>

        <div className="flex items-end justify-end">
          <div className="w-full rounded-xl bg-emerald-50 px-3 py-2 text-center text-xs font-semibold text-emerald-800">
            {filteredStations.length} verified station(s) shown
          </div>
        </div>
      </div>

      {loading ? (
        <LoadingSpinner label="Loading verified stations..." />
      ) : (
        <div className="space-y-6">
          <StationMap
            stations={filteredStations}
            userLocation={userLocation}
            selectedGrade={selectedGrade}
            officialPrices={officialPrices}
            onSelectOrder={(station) => {
              setOrderStation(station);
              setOrderForm((prev) => ({
                ...prev,
                fuel_grade: selectedGrade || FUEL_GRADES[0],
              }));
            }}
            onSelectRate={(station) => setRateStation(station)}
          />

          {/* Station Cards List */}
          {filteredStations.length === 0 ? (
            <EmptyState
              icon={MapPin}
              title="No matching stations found"
              description="Try expanding your distance filter or clearing the fuel grade filter."
            />
          ) : (
            <div className="grid gap-4 md:grid-cols-2">
              {filteredStations.map((station) => {
                const fuels = station.fuels || station.inventory || [];
                return (
                  <div
                    key={station.id}
                    className="flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
                  >
                    <div>
                      <div className="flex items-start justify-between gap-3">
                        <div>
                          <h3 className="text-base font-bold text-slate-900">{station.name}</h3>
                          <p className="text-xs text-slate-500">{station.address}</p>
                        </div>
                        <div className="text-right">
                          <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2.5 py-0.5 text-xs font-semibold text-amber-700">
                            <Star className="h-3.5 w-3.5 fill-amber-400 text-amber-500" />
                            {station.average_rating
                              ? Number(station.average_rating).toFixed(1)
                              : 'New'}
                          </span>
                          {station.distance_km !== null && station.distance_km !== undefined && (
                            <p className="mt-1 text-xs font-medium text-emerald-700">
                              {Number(station.distance_km).toFixed(1)} km
                            </p>
                          )}
                        </div>
                      </div>

                      <div className="mt-4 space-y-2 border-t border-slate-100 pt-3">
                        {fuels.length === 0 ? (
                          <div className="flex items-center justify-between text-xs">
                            <span className="text-slate-500">Fuel inventory status</span>
                            <StatusBadge status="Unknown" />
                          </div>
                        ) : (
                          fuels.map((f) => {
                            const grade = f.fuel_grade || f.grade;
                            const price = f.official_price ?? priceMap[grade];
                            return (
                              <div
                                key={grade}
                                className="flex flex-wrap items-center justify-between gap-2 text-xs"
                              >
                                <div className="flex items-center gap-2">
                                  <span className="font-semibold text-slate-800">{grade}</span>
                                  {price && (
                                    <span className="text-slate-500">
                                      ({formatCurrency(price)}/L)
                                    </span>
                                  )}
                                </div>
                                <div className="flex items-center gap-2">
                                  {f.quantity_liters !== undefined && (
                                    <span className="text-slate-500">{f.quantity_liters} L</span>
                                  )}
                                  <StatusBadge status={normalizeFuelStatus(f.status)} />
                                </div>
                              </div>
                            );
                          })
                        )}
                      </div>
                    </div>

                    <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-3">
                      <StaleIndicator updatedAt={station.last_updated_at || station.updated_at} />
                      <div className="flex gap-2">
                        <button
                          type="button"
                          onClick={() => setRateStation(station)}
                          className="rounded-xl border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                        >
                          Rate Station
                        </button>
                        <button
                          type="button"
                          onClick={() => setOrderStation(station)}
                          className="rounded-xl bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700"
                        >
                          Order Delivery
                        </button>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* Delivery Order Modal (Cash on Delivery only) */}
      <Modal
        isOpen={Boolean(orderStation)}
        onClose={() => setOrderStation(null)}
        title={`Order Fuel Delivery — ${orderStation?.name || ''}`}
      >
        <form onSubmit={handlePlaceOrder} className="space-y-4">
          <div className="rounded-xl bg-slate-50 px-3 py-2 text-xs text-slate-600">
            Payment Method: <strong className="text-slate-900">Cash on Delivery</strong> (online payment is not supported).
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor="modal-order-grade" className="block text-xs font-semibold text-slate-700">
                Fuel Grade
              </label>
              <select
                id="modal-order-grade"
                value={orderForm.fuel_grade}
                onChange={(e) => setOrderForm((p) => ({ ...p, fuel_grade: e.target.value }))}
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
              <label htmlFor="modal-order-qty" className="block text-xs font-semibold text-slate-700">
                Quantity (Liters)
              </label>
              <input
                id="modal-order-qty"
                type="number"
                min="1"
                step="0.5"
                required
                value={orderForm.quantity_liters}
                onChange={(e) => setOrderForm((p) => ({ ...p, quantity_liters: e.target.value }))}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>

          <div>
            <label htmlFor="modal-order-address" className="block text-xs font-semibold text-slate-700">
              Delivery Address
            </label>
            <input
              id="modal-order-address"
              type="text"
              required
              value={orderForm.delivery_address}
              onChange={(e) => setOrderForm((p) => ({ ...p, delivery_address: e.target.value }))}
              placeholder="House 14, Road 6, Dhanmondi, Dhaka"
              className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <div>
            <label htmlFor="modal-order-notes" className="block text-xs font-semibold text-slate-700">
              Delivery Notes (Optional)
            </label>
            <textarea
              id="modal-order-notes"
              rows={2}
              value={orderForm.notes}
              onChange={(e) => setOrderForm((p) => ({ ...p, notes: e.target.value }))}
              className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setOrderStation(null)}
              className="rounded-xl border border-slate-200 px-4 py-2 text-sm font-medium text-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submittingOrder}
              className="rounded-xl bg-emerald-600 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
            >
              {submittingOrder ? 'Placing order...' : 'Confirm Order'}
            </button>
          </div>
        </form>
      </Modal>

      {/* Station Rating Modal */}
      <Modal
        isOpen={Boolean(rateStation)}
        onClose={() => setRateStation(null)}
        title={`Rate Station — ${rateStation?.name || ''}`}
      >
        <form onSubmit={handleSubmitRating} className="space-y-4">
          <div>
            <label htmlFor="rating-stars" className="block text-xs font-semibold text-slate-700">
              Rating (1 to 5 Stars)
            </label>
            <select
              id="rating-stars"
              value={ratingForm.rating}
              onChange={(e) => setRatingForm((p) => ({ ...p, rating: Number(e.target.value) }))}
              className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            >
              {[5, 4, 3, 2, 1].map((n) => (
                <option key={n} value={n}>
                  {n} Star{n > 1 ? 's' : ''}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="rating-comment" className="block text-xs font-semibold text-slate-700">
              Review Comment
            </label>
            <textarea
              id="rating-comment"
              rows={3}
              value={ratingForm.comment}
              onChange={(e) => setRatingForm((p) => ({ ...p, comment: e.target.value }))}
              placeholder="Share feedback on stock accuracy and service speed..."
              className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setRateStation(null)}
              className="rounded-xl border border-slate-200 px-4 py-2 text-sm font-medium text-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submittingRating}
              className="rounded-xl bg-emerald-600 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
            >
              {submittingRating ? 'Submitting...' : 'Submit Rating'}
            </button>
          </div>
        </form>
      </Modal>
    </DashboardLayout>
  );
}

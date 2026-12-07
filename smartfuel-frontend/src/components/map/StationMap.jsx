import { useEffect } from 'react';
import { CircleMarker, MapContainer, Popup, TileLayer, useMap } from 'react-leaflet';
import 'leaflet/dist/leaflet.css';
import { DEFAULT_MAP_CENTER } from '../../utils/constants';
import { formatCurrency, normalizeFuelStatus } from '../../utils/formatters';
import StatusBadge from '../common/StatusBadge';
import StaleIndicator from '../common/StaleIndicator';

const STATUS_COLORS = {
  Available: { color: '#047857', fillColor: '#10b981' },
  Low: { color: '#b45309', fillColor: '#f59e0b' },
  Out: { color: '#b91c1c', fillColor: '#ef4444' },
  Unknown: { color: '#475569', fillColor: '#94a3b8' },
};

function getStationAggregateStatus(station, selectedGrade) {
  const fuels = station.fuels || station.inventory || [];
  if (selectedGrade) {
    const match = fuels.find(
      (f) => String(f.fuel_grade || f.grade).toLowerCase() === selectedGrade.toLowerCase()
    );
    return normalizeFuelStatus(match?.status);
  }
  const statuses = fuels.map((f) => normalizeFuelStatus(f.status));
  if (statuses.includes('Available')) return 'Available';
  if (statuses.includes('Low')) return 'Low';
  if (statuses.includes('Out')) return 'Out';
  return normalizeFuelStatus(station.status);
}

function MapRecenter({ center }) {
  const map = useMap();
  useEffect(() => {
    if (center && Array.isArray(center) && center.length === 2) {
      map.setView(center, map.getZoom(), { animate: true });
    }
  }, [center, map]);
  return null;
}

export default function StationMap({
  stations = [],
  userLocation = null,
  selectedGrade = '',
  officialPrices = [],
  onSelectOrder,
  onSelectRate,
}) {
  const priceMap = Object.fromEntries(
    (officialPrices || []).map((p) => [p.fuel_grade || p.grade, p.price_per_liter ?? p.price])
  );

  const firstStation = stations.find(
    (s) => s.latitude !== undefined && s.longitude !== undefined
  );
  const center = userLocation
    ? [userLocation.lat, userLocation.lng]
    : firstStation
    ? [Number(firstStation.latitude), Number(firstStation.longitude)]
    : DEFAULT_MAP_CENTER;

  return (
    <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-4 py-3">
        <span className="text-sm font-semibold text-slate-800">
          Verified Stations Map (OpenStreetMap)
        </span>
        <div className="flex flex-wrap items-center gap-3 text-xs text-slate-600">
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-full bg-emerald-500" /> Available
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-full bg-amber-500" /> Low
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-full bg-red-500" /> Out
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-full bg-slate-400" /> Unknown
          </span>
        </div>
      </div>

      <div className="h-[420px] w-full">
        <MapContainer center={center} zoom={12} className="h-full w-full">
          <MapRecenter center={center} />
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />

          {userLocation && (
            <CircleMarker
              center={[userLocation.lat, userLocation.lng]}
              radius={8}
              pathOptions={{ color: '#1d4ed8', fillColor: '#3b82f6', fillOpacity: 0.9 }}
            >
              <Popup>
                <p className="text-xs font-semibold text-slate-900">Your Reference Location</p>
              </Popup>
            </CircleMarker>
          )}

          {stations.map((station) => {
            const lat = Number(station.latitude);
            const lng = Number(station.longitude);
            if (Number.isNaN(lat) || Number.isNaN(lng)) return null;

            const aggregateStatus = getStationAggregateStatus(station, selectedGrade);
            const markerColors = STATUS_COLORS[aggregateStatus] || STATUS_COLORS.Unknown;
            const fuels = station.fuels || station.inventory || [];

            return (
              <CircleMarker
                key={station.id}
                center={[lat, lng]}
                radius={10}
                pathOptions={{
                  color: markerColors.color,
                  fillColor: markerColors.fillColor,
                  fillOpacity: 0.85,
                  weight: 2,
                }}
              >
                <Popup maxWidth={300}>
                  <div className="min-w-[230px] space-y-2 py-1">
                    <div>
                      <h4 className="text-sm font-bold text-slate-900">{station.name}</h4>
                      <p className="text-xs text-slate-500">{station.address}</p>
                      {station.distance_km !== undefined && station.distance_km !== null && (
                        <p className="mt-0.5 text-xs font-medium text-emerald-700">
                          {Number(station.distance_km).toFixed(1)} km away
                        </p>
                      )}
                    </div>

                    <div className="space-y-1 border-t border-slate-100 pt-2">
                      {fuels.length === 0 ? (
                        <StatusBadge status="Unknown" />
                      ) : (
                        fuels.map((f) => {
                          const grade = f.fuel_grade || f.grade;
                          const officialPrice = f.official_price ?? priceMap[grade];
                          return (
                            <div
                              key={grade}
                              className="flex items-center justify-between gap-2 text-xs"
                            >
                              <span className="font-medium text-slate-700">
                                {grade}
                                {officialPrice ? ` (${formatCurrency(officialPrice)}/L)` : ''}
                              </span>
                              <StatusBadge status={normalizeFuelStatus(f.status)} />
                            </div>
                          );
                        })
                      )}
                    </div>

                    <div className="border-t border-slate-100 pt-1.5">
                      <StaleIndicator updatedAt={station.last_updated_at || station.updated_at} />
                    </div>

                    <div className="flex gap-2 pt-1">
                      {onSelectOrder && (
                        <button
                          type="button"
                          onClick={() => onSelectOrder(station)}
                          className="flex-1 rounded-lg bg-emerald-600 px-2.5 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700"
                        >
                          Order Delivery
                        </button>
                      )}
                      {onSelectRate && (
                        <button
                          type="button"
                          onClick={() => onSelectRate(station)}
                          className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                        >
                          Rate
                        </button>
                      )}
                    </div>
                  </div>
                </Popup>
              </CircleMarker>
            );
          })}
        </MapContainer>
      </div>
    </div>
  );
}

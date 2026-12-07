import { useCallback, useEffect, useState } from 'react';
import { Bell, Car, Fuel, Plus } from 'lucide-react';
import DashboardLayout from '../../components/layout/DashboardLayout';
import PredictionBadge from '../../components/common/PredictionBadge';
import AlertBanner from '../../components/common/AlertBanner';
import LoadingSpinner from '../../components/common/LoadingSpinner';
import EmptyState from '../../components/common/EmptyState';
import { CUSTOMER_NAV_ITEMS } from './customerNav';
import { customerService } from '../../services/customerService';
import { FUEL_GRADES } from '../../utils/constants';
import { extractErrorMessage, formatCurrency, formatDateTime } from '../../utils/formatters';

export default function VehiclesPage() {
  const [vehicles, setVehicles] = useState([]);
  const [fillUps, setFillUps] = useState([]);
  const [reminders, setReminders] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const [vehicleForm, setVehicleForm] = useState({
    name: '',
    plate_number: '',
    fuel_grade: FUEL_GRADES[0],
    tank_capacity_liters: '',
    avg_mileage_km_per_liter: '',
  });
  const [savingVehicle, setSavingVehicle] = useState(false);

  const [fillUpForm, setFillUpForm] = useState({
    vehicle_id: '',
    fuel_grade: FUEL_GRADES[0],
    liters: '',
    odometer_km: '',
    total_cost: '',
  });
  const [savingFillUp, setSavingFillUp] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [vehRes, fillRes, remRes] = await Promise.all([
        customerService.getVehicles(),
        customerService.getFillUpHistory(),
        customerService.getRefuelingReminders(),
      ]);
      const vehList = Array.isArray(vehRes) ? vehRes : vehRes?.vehicles || [];
      setVehicles(vehList);
      setFillUps(Array.isArray(fillRes) ? fillRes : fillRes?.fillups || []);
      setReminders(Array.isArray(remRes) ? remRes : remRes?.reminders || []);
      if (vehList.length > 0 && !fillUpForm.vehicle_id) {
        setFillUpForm((prev) => ({ ...prev, vehicle_id: String(vehList[0].id) }));
      }
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load vehicles and fill-up history.'));
    } finally {
      setLoading(false);
    }
  }, [fillUpForm.vehicle_id]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleRegisterVehicle = async (e) => {
    e.preventDefault();
    setSavingVehicle(true);
    setError('');
    setSuccess('');
    try {
      await customerService.registerVehicle({
        name: vehicleForm.name.trim(),
        plate_number: vehicleForm.plate_number.trim(),
        fuel_grade: vehicleForm.fuel_grade,
        tank_capacity_liters: Number(vehicleForm.tank_capacity_liters),
        avg_mileage_km_per_liter: Number(vehicleForm.avg_mileage_km_per_liter),
      });
      setSuccess('Vehicle registered successfully.');
      setVehicleForm({
        name: '',
        plate_number: '',
        fuel_grade: FUEL_GRADES[0],
        tank_capacity_liters: '',
        avg_mileage_km_per_liter: '',
      });
      loadData();
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to register vehicle.'));
    } finally {
      setSavingVehicle(false);
    }
  };

  const handleRecordFillUp = async (e) => {
    e.preventDefault();
    setSavingFillUp(true);
    setError('');
    setSuccess('');
    try {
      await customerService.recordFillUp({
        vehicle_id: fillUpForm.vehicle_id,
        fuel_grade: fillUpForm.fuel_grade,
        liters: Number(fillUpForm.liters),
        odometer_km: Number(fillUpForm.odometer_km),
        total_cost: Number(fillUpForm.total_cost),
      });
      setSuccess('Fuel fill-up recorded. AI refueling reminders updated.');
      setFillUpForm((prev) => ({ ...prev, liters: '', odometer_km: '', total_cost: '' }));
      loadData();
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to record fuel fill-up.'));
    } finally {
      setSavingFillUp(false);
    }
  };

  return (
    <DashboardLayout
      title="Vehicles, Fill-Up History & AI Reminders"
      subtitle="Register vehicles, log fuel fill-ups, and track AI-predicted refueling dates"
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
        <LoadingSpinner label="Loading vehicles & history..." />
      ) : (
        <div className="space-y-6">
          {/* AI Refueling Reminders */}
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="mb-4 flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Bell className="h-5 w-5 text-violet-600" />
                <h2 className="text-base font-semibold text-slate-900">
                  AI Refueling Reminders
                </h2>
              </div>
              <PredictionBadge />
            </div>
            {reminders.length === 0 ? (
              <p className="text-sm text-slate-500">
                No active reminders yet. Log fill-ups for your registered vehicles to generate AI predictions.
              </p>
            ) : (
              <div className="grid gap-3 md:grid-cols-2">
                {reminders.map((rem, idx) => (
                  <div
                    key={rem.id || idx}
                    className="rounded-xl border border-violet-200 bg-violet-50/50 p-4"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-bold text-slate-900">
                        {rem.vehicle_name || rem.plate_number}
                      </span>
                      <PredictionBadge />
                    </div>
                    <p className="mt-1 text-xs text-slate-700">
                      {rem.message ||
                        `Estimated ${rem.predicted_days_left} days remaining (${rem.fuel_grade})`}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </section>

          <div className="grid gap-6 lg:grid-cols-2">
            {/* Vehicle Registration Form */}
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="mb-4 flex items-center gap-2">
                <Plus className="h-5 w-5 text-emerald-600" />
                <h2 className="text-base font-semibold text-slate-900">Register a Vehicle</h2>
              </div>

              <form onSubmit={handleRegisterVehicle} className="space-y-3">
                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label htmlFor="veh-name" className="block text-xs font-semibold text-slate-700">
                      Vehicle Model / Label
                    </label>
                    <input
                      id="veh-name"
                      type="text"
                      required
                      value={vehicleForm.name}
                      onChange={(e) => setVehicleForm((p) => ({ ...p, name: e.target.value }))}
                      placeholder="Toyota Corolla"
                      className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label htmlFor="veh-plate" className="block text-xs font-semibold text-slate-700">
                      Plate Number
                    </label>
                    <input
                      id="veh-plate"
                      type="text"
                      required
                      value={vehicleForm.plate_number}
                      onChange={(e) =>
                        setVehicleForm((p) => ({ ...p, plate_number: e.target.value }))
                      }
                      placeholder="DHK-GA-11-2233"
                      className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                </div>

                <div className="grid gap-3 sm:grid-cols-3">
                  <div>
                    <label htmlFor="veh-grade" className="block text-xs font-semibold text-slate-700">
                      Fuel Grade
                    </label>
                    <select
                      id="veh-grade"
                      value={vehicleForm.fuel_grade}
                      onChange={(e) =>
                        setVehicleForm((p) => ({ ...p, fuel_grade: e.target.value }))
                      }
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
                    <label htmlFor="veh-tank" className="block text-xs font-semibold text-slate-700">
                      Tank (Liters)
                    </label>
                    <input
                      id="veh-tank"
                      type="number"
                      min="1"
                      step="0.5"
                      required
                      value={vehicleForm.tank_capacity_liters}
                      onChange={(e) =>
                        setVehicleForm((p) => ({ ...p, tank_capacity_liters: e.target.value }))
                      }
                      className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label htmlFor="veh-mileage" className="block text-xs font-semibold text-slate-700">
                      Avg km/L
                    </label>
                    <input
                      id="veh-mileage"
                      type="number"
                      min="1"
                      step="0.1"
                      required
                      value={vehicleForm.avg_mileage_km_per_liter}
                      onChange={(e) =>
                        setVehicleForm((p) => ({
                          ...p,
                          avg_mileage_km_per_liter: e.target.value,
                        }))
                      }
                      className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                </div>

                <button
                  type="submit"
                  disabled={savingVehicle}
                  className="w-full rounded-xl bg-emerald-600 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
                >
                  {savingVehicle ? 'Saving vehicle...' : 'Register Vehicle'}
                </button>
              </form>
            </section>

            {/* Record Fuel Fill-Up */}
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="mb-4 flex items-center gap-2">
                <Fuel className="h-5 w-5 text-emerald-600" />
                <h2 className="text-base font-semibold text-slate-900">Log Fuel Fill-Up</h2>
              </div>

              {vehicles.length === 0 ? (
                <EmptyState
                  icon={Car}
                  title="Register a vehicle first"
                  description="You need at least one registered vehicle to log fill-up records."
                />
              ) : (
                <form onSubmit={handleRecordFillUp} className="space-y-3">
                  <div className="grid gap-3 sm:grid-cols-2">
                    <div>
                      <label htmlFor="fill-veh" className="block text-xs font-semibold text-slate-700">
                        Vehicle
                      </label>
                      <select
                        id="fill-veh"
                        value={fillUpForm.vehicle_id}
                        onChange={(e) =>
                          setFillUpForm((p) => ({ ...p, vehicle_id: e.target.value }))
                        }
                        className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                      >
                        {vehicles.map((v) => (
                          <option key={v.id} value={v.id}>
                            {v.name} ({v.plate_number})
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label htmlFor="fill-grade" className="block text-xs font-semibold text-slate-700">
                        Fuel Grade
                      </label>
                      <select
                        id="fill-grade"
                        value={fillUpForm.fuel_grade}
                        onChange={(e) =>
                          setFillUpForm((p) => ({ ...p, fuel_grade: e.target.value }))
                        }
                        className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                      >
                        {FUEL_GRADES.map((g) => (
                          <option key={g} value={g}>
                            {g}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>

                  <div className="grid gap-3 sm:grid-cols-3">
                    <div>
                      <label htmlFor="fill-liters" className="block text-xs font-semibold text-slate-700">
                        Liters
                      </label>
                      <input
                        id="fill-liters"
                        type="number"
                        min="0.5"
                        step="0.1"
                        required
                        value={fillUpForm.liters}
                        onChange={(e) => setFillUpForm((p) => ({ ...p, liters: e.target.value }))}
                        className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                      />
                    </div>
                    <div>
                      <label htmlFor="fill-odo" className="block text-xs font-semibold text-slate-700">
                        Odometer (km)
                      </label>
                      <input
                        id="fill-odo"
                        type="number"
                        min="0"
                        required
                        value={fillUpForm.odometer_km}
                        onChange={(e) =>
                          setFillUpForm((p) => ({ ...p, odometer_km: e.target.value }))
                        }
                        className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                      />
                    </div>
                    <div>
                      <label htmlFor="fill-cost" className="block text-xs font-semibold text-slate-700">
                        Total Cost
                      </label>
                      <input
                        id="fill-cost"
                        type="number"
                        min="0"
                        step="0.01"
                        required
                        value={fillUpForm.total_cost}
                        onChange={(e) =>
                          setFillUpForm((p) => ({ ...p, total_cost: e.target.value }))
                        }
                        className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                      />
                    </div>
                  </div>

                  <button
                    type="submit"
                    disabled={savingFillUp}
                    className="w-full rounded-xl bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-60"
                  >
                    {savingFillUp ? 'Recording fill-up...' : 'Record Fill-Up'}
                  </button>
                </form>
              )}
            </section>
          </div>

          {/* Registered Vehicles Table */}
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="mb-3 text-base font-semibold text-slate-900">Registered Vehicles</h2>
            {vehicles.length === 0 ? (
              <p className="text-sm text-slate-500">No vehicles registered yet.</p>
            ) : (
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {vehicles.map((v) => (
                  <div key={v.id} className="rounded-xl border border-slate-100 bg-slate-50 p-4">
                    <p className="text-sm font-bold text-slate-900">{v.name}</p>
                    <p className="text-xs text-slate-500">{v.plate_number}</p>
                    <div className="mt-2 flex flex-wrap gap-2 text-xs text-slate-600">
                      <span className="rounded-md bg-white px-2 py-0.5 ring-1 ring-slate-200">
                        {v.fuel_grade}
                      </span>
                      <span>Tank: {v.tank_capacity_liters} L</span>
                      <span>{v.avg_mileage_km_per_liter} km/L</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* Fill-Up History */}
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="mb-3 text-base font-semibold text-slate-900">Fuel Fill-Up History</h2>
            {fillUps.length === 0 ? (
              <p className="text-sm text-slate-500">No fill-up records found.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b border-slate-100 text-xs uppercase text-slate-500">
                      <th className="py-2 pr-4">Date</th>
                      <th className="py-2 px-3">Vehicle</th>
                      <th className="py-2 px-3">Fuel Grade</th>
                      <th className="py-2 px-3">Liters</th>
                      <th className="py-2 px-3">Odometer</th>
                      <th className="py-2 pl-3">Cost</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {fillUps.map((f) => (
                      <tr key={f.id}>
                        <td className="py-2.5 pr-4 text-xs text-slate-600">
                          {formatDateTime(f.filled_at || f.created_at)}
                        </td>
                        <td className="py-2.5 px-3 font-medium text-slate-900">
                          {f.vehicle_name || f.plate_number || f.vehicle_id}
                        </td>
                        <td className="py-2.5 px-3">{f.fuel_grade}</td>
                        <td className="py-2.5 px-3">{f.liters} L</td>
                        <td className="py-2.5 px-3">{f.odometer_km} km</td>
                        <td className="py-2.5 pl-3 font-medium">
                          {formatCurrency(f.total_cost)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </div>
      )}
    </DashboardLayout>
  );
}

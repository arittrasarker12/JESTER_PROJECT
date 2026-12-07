import { useState } from 'react';
import { Link, Navigate, useNavigate } from 'react-router-dom';
import { Fuel } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import AlertBanner from '../../components/common/AlertBanner';
import ThemeToggle from '../../components/common/ThemeToggle';
import { USER_ROLES } from '../../utils/constants';
import { extractErrorMessage } from '../../utils/formatters';

const REGISTRATION_ROLES = [
  { value: USER_ROLES.CUSTOMER, label: 'Customer' },
  { value: USER_ROLES.STATION_MANAGER, label: 'Station Manager' },
  { value: USER_ROLES.DELIVERY_PARTNER, label: 'Delivery Partner' },
  { value: USER_ROLES.ADMIN, label: 'Admin' },
];

export default function RegisterPage() {
  const { isAuthenticated, user, register, getHomePath } = useAuth();
  const navigate = useNavigate();

  const [form, setForm] = useState({
    full_name: '',
    email: '',
    phone: '',
    password: '',
    confirm_password: '',
    role: USER_ROLES.CUSTOMER,
    station_name: '',
    station_address: '',
    station_license: '',
    latitude: '',
    longitude: '',
    vehicle_type: 'Motorcycle',
    vehicle_number: '',
    driving_license: '',
    admin_invite_code: '',
  });

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  if (isAuthenticated && user) {
    return <Navigate to={getHomePath(user.role)} replace />;
  }

  const updateField = (field, value) => {
    setForm((prev) => ({ ...prev, [field]: value }));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSuccess('');

    if (form.password !== form.confirm_password) {
      setError('Passwords do not match.');
      return;
    }
    if (form.password.length < 6) {
      setError('Password must be at least 6 characters.');
      return;
    }

    const payload = {
      full_name: form.full_name.trim(),
      email: form.email.trim(),
      phone: form.phone.trim(),
      password: form.password,
      role: form.role,
    };

    if (form.role === USER_ROLES.STATION_MANAGER) {
      payload.station = {
        name: form.station_name.trim(),
        address: form.station_address.trim(),
        license_number: form.station_license.trim(),
        latitude: Number(form.latitude),
        longitude: Number(form.longitude),
      };
    }

    if (form.role === USER_ROLES.DELIVERY_PARTNER) {
      payload.delivery_partner = {
        vehicle_type: form.vehicle_type,
        vehicle_number: form.vehicle_number.trim(),
        driving_license: form.driving_license.trim(),
      };
    }

    if (form.role === USER_ROLES.ADMIN && form.admin_invite_code.trim()) {
      payload.admin_invite_code = form.admin_invite_code.trim();
    }

    setLoading(true);
    try {
      const response = await register(payload);
      if (response.access_token || response.token) {
        const role = response.user?.role || form.role;
        navigate(getHomePath(role), { replace: true });
      } else {
        setSuccess(
          response.message ||
            'Registration submitted successfully. Please wait for verification or sign in.'
        );
      }
    } catch (err) {
      setError(extractErrorMessage(err, 'Registration failed. Please check your details.'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="relative flex min-h-screen flex-col justify-center bg-gradient-to-br from-slate-900 via-slate-800 to-emerald-950 px-4 py-10 sm:px-6 lg:px-8">
      <div className="absolute right-4 top-4 sm:right-6 sm:top-6">
        <ThemeToggle variant="auth" />
      </div>
      <div className="mx-auto w-full max-w-xl">
        <div className="mb-6 text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-emerald-500 text-white shadow-lg">
            <Fuel className="h-7 w-7" aria-hidden="true" />
          </div>
          <h1 className="mt-3 text-2xl font-bold text-white">Create a SmartFuel Account</h1>
        </div>

        <div className="rounded-2xl bg-white p-6 shadow-2xl sm:p-8">
          <form onSubmit={handleSubmit} className="space-y-4">
            {error && <AlertBanner type="error" message={error} onClose={() => setError('')} />}
            {success && <AlertBanner type="success" message={success} />}

            <div>
              <label htmlFor="reg-role" className="block text-sm font-medium text-slate-700">
                Account Role
              </label>
              <select
                id="reg-role"
                value={form.role}
                onChange={(e) => updateField('role', e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-900 focus:border-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
              >
                {REGISTRATION_ROLES.map((r) => (
                  <option key={r.value} value={r.value}>
                    {r.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label htmlFor="reg-name" className="block text-sm font-medium text-slate-700">
                  Full Name
                </label>
                <input
                  id="reg-name"
                  type="text"
                  required
                  value={form.full_name}
                  onChange={(e) => updateField('full_name', e.target.value)}
                  placeholder="Alex Rahman"
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
                />
              </div>

              <div>
                <label htmlFor="reg-phone" className="block text-sm font-medium text-slate-700">
                  Phone Number
                </label>
                <input
                  id="reg-phone"
                  type="tel"
                  required
                  value={form.phone}
                  onChange={(e) => updateField('phone', e.target.value)}
                  placeholder="+8801700000000"
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
                />
              </div>
            </div>

            <div>
              <label htmlFor="reg-email" className="block text-sm font-medium text-slate-700">
                Email Address
              </label>
              <input
                id="reg-email"
                type="email"
                required
                value={form.email}
                onChange={(e) => updateField('email', e.target.value)}
                placeholder="you@example.com"
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
              />
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label htmlFor="reg-password" className="block text-sm font-medium text-slate-700">
                  Password
                </label>
                <input
                  id="reg-password"
                  type="password"
                  required
                  value={form.password}
                  onChange={(e) => updateField('password', e.target.value)}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
                />
              </div>

              <div>
                <label htmlFor="reg-confirm" className="block text-sm font-medium text-slate-700">
                  Confirm Password
                </label>
                <input
                  id="reg-confirm"
                  type="password"
                  required
                  value={form.confirm_password}
                  onChange={(e) => updateField('confirm_password', e.target.value)}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
                />
              </div>
            </div>

            {form.role === USER_ROLES.STATION_MANAGER && (
              <div className="space-y-3 rounded-xl border border-slate-200 bg-slate-50 p-4">
                <p className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                  Station Registration Details (Pending Admin Verification)
                </p>
                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label htmlFor="station-name" className="block text-xs font-medium text-slate-700">
                      Station Name
                    </label>
                    <input
                      id="station-name"
                      type="text"
                      required
                      value={form.station_name}
                      onChange={(e) => updateField('station_name', e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label htmlFor="station-license" className="block text-xs font-medium text-slate-700">
                      License Number
                    </label>
                    <input
                      id="station-license"
                      type="text"
                      required
                      value={form.station_license}
                      onChange={(e) => updateField('station_license', e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                    />
                  </div>
                </div>
                <div>
                  <label htmlFor="station-address" className="block text-xs font-medium text-slate-700">
                    Station Address
                  </label>
                  <input
                    id="station-address"
                    type="text"
                    required
                    value={form.station_address}
                    onChange={(e) => updateField('station_address', e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                  />
                </div>
                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label htmlFor="station-lat" className="block text-xs font-medium text-slate-700">
                      Latitude
                    </label>
                    <input
                      id="station-lat"
                      type="number"
                      step="any"
                      required
                      value={form.latitude}
                      onChange={(e) => updateField('latitude', e.target.value)}
                      placeholder="23.8103"
                      className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label htmlFor="station-lng" className="block text-xs font-medium text-slate-700">
                      Longitude
                    </label>
                    <input
                      id="station-lng"
                      type="number"
                      step="any"
                      required
                      value={form.longitude}
                      onChange={(e) => updateField('longitude', e.target.value)}
                      placeholder="90.4125"
                      className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                    />
                  </div>
                </div>
              </div>
            )}

            {form.role === USER_ROLES.DELIVERY_PARTNER && (
              <div className="space-y-3 rounded-xl border border-slate-200 bg-slate-50 p-4">
                <p className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                  Delivery Partner Details (Pending Admin Verification)
                </p>
                <div className="grid gap-3 sm:grid-cols-3">
                  <div>
                    <label htmlFor="dp-vehicle-type" className="block text-xs font-medium text-slate-700">
                      Vehicle Type
                    </label>
                    <select
                      id="dp-vehicle-type"
                      value={form.vehicle_type}
                      onChange={(e) => updateField('vehicle_type', e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                    >
                      <option value="Motorcycle">Motorcycle</option>
                      <option value="Van">Van</option>
                      <option value="Pickup Truck">Pickup Truck</option>
                    </select>
                  </div>
                  <div>
                    <label htmlFor="dp-vehicle-num" className="block text-xs font-medium text-slate-700">
                      Vehicle Number
                    </label>
                    <input
                      id="dp-vehicle-num"
                      type="text"
                      required
                      value={form.vehicle_number}
                      onChange={(e) => updateField('vehicle_number', e.target.value)}
                      placeholder="DHK-LA-1234"
                      className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label htmlFor="dp-license" className="block text-xs font-medium text-slate-700">
                      Driving License
                    </label>
                    <input
                      id="dp-license"
                      type="text"
                      required
                      value={form.driving_license}
                      onChange={(e) => updateField('driving_license', e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                    />
                  </div>
                </div>
              </div>
            )}

            {form.role === USER_ROLES.ADMIN && (
              <div className="space-y-2 rounded-xl border border-slate-200 bg-slate-50 p-4">
                <p className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                  Admin Registration
                </p>
                <div>
                  <label htmlFor="admin-invite-code" className="block text-xs font-medium text-slate-700">
                    Admin Invite Code (if required)
                  </label>
                  <input
                    id="admin-invite-code"
                    type="text"
                    value={form.admin_invite_code}
                    onChange={(e) => updateField('admin_invite_code', e.target.value)}
                    placeholder="Optional authorization code"
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                  />
                </div>
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="flex w-full items-center justify-center rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {loading ? 'Creating account...' : 'Register'}
            </button>
          </form>

          <p className="mt-6 text-center text-sm text-slate-600">
            Already have an account?{' '}
            <Link to="/login" className="font-semibold text-emerald-600 hover:text-emerald-700">
              Sign in
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}

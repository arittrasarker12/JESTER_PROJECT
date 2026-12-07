import { useState } from 'react';
import { Link, Navigate, useSearchParams } from 'react-router-dom';
import { Fuel, KeyRound, Mail } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { authService } from '../../services/authService';
import AlertBanner from '../../components/common/AlertBanner';
import ThemeToggle from '../../components/common/ThemeToggle';
import { extractErrorMessage } from '../../utils/formatters';

export default function ForgotPasswordPage({ initialStep = 'request' }) {
  const { isAuthenticated, user, getHomePath } = useAuth();
  const [searchParams] = useSearchParams();
  const urlToken = searchParams.get('token') || '';

  const [step, setStep] = useState(
    urlToken || initialStep === 'reset' ? 'reset' : 'request'
  );
  const [email, setEmail] = useState('');
  const [token, setToken] = useState(urlToken);
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  if (isAuthenticated && user) {
    return <Navigate to={getHomePath(user.role)} replace />;
  }

  const handleRequestReset = async (e) => {
    e.preventDefault();
    setError('');
    setSuccess('');
    setLoading(true);
    try {
      const response = await authService.forgotPassword({ email: email.trim() });
      if (response?.reset_token) {
        setToken(response.reset_token);
      }
      setSuccess(
        response?.message ||
          'If an account exists for that email, a password reset token has been sent.'
      );
      setStep('reset');
    } catch (err) {
      setError(extractErrorMessage(err, 'Could not process password reset request.'));
    } finally {
      setLoading(false);
    }
  };

  const handleResetPassword = async (e) => {
    e.preventDefault();
    setError('');
    setSuccess('');

    if (newPassword.length < 6) {
      setError('New password must be at least 6 characters.');
      return;
    }
    if (newPassword !== confirmPassword) {
      setError('Passwords do not match.');
      return;
    }

    setLoading(true);
    try {
      const response = await authService.resetPassword({
        token: token.trim(),
        new_password: newPassword,
      });
      setSuccess(
        response?.message || 'Password updated successfully. You can now sign in.'
      );
      setNewPassword('');
      setConfirmPassword('');
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to reset password. Please check your token.'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="relative flex min-h-screen flex-col justify-center bg-gradient-to-br from-slate-900 via-slate-800 to-emerald-950 px-4 py-12 sm:px-6 lg:px-8">
      <div className="absolute right-4 top-4 sm:right-6 sm:top-6">
        <ThemeToggle variant="auth" />
      </div>
      <div className="mx-auto w-full max-w-md">
        <div className="mb-8 text-center">
          <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-emerald-500 text-white shadow-lg shadow-emerald-500/30">
            <Fuel className="h-8 w-8" aria-hidden="true" />
          </div>
          <h1 className="mt-4 text-3xl font-bold tracking-tight text-white">SmartFuel</h1>
          <p className="mt-1.5 text-sm text-slate-300">Account Password Recovery</p>
        </div>

        <div className="rounded-2xl bg-white p-8 shadow-2xl">
          <div className="mb-5 flex rounded-xl bg-slate-100 p-1">
            <button
              type="button"
              onClick={() => {
                setStep('request');
                setError('');
              }}
              className={`flex-1 rounded-lg py-2 text-xs font-semibold transition ${
                step === 'request'
                  ? 'bg-white text-slate-900 shadow-sm'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              1. Request Reset
            </button>
            <button
              type="button"
              onClick={() => {
                setStep('reset');
                setError('');
              }}
              className={`flex-1 rounded-lg py-2 text-xs font-semibold transition ${
                step === 'reset'
                  ? 'bg-white text-slate-900 shadow-sm'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              2. Set New Password
            </button>
          </div>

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

          {step === 'request' ? (
            <form onSubmit={handleRequestReset} className="space-y-4">
              <div>
                <h2 className="text-lg font-bold text-slate-900">Forgot your password?</h2>
                <p className="mt-1 text-xs text-slate-500">
                  Enter your registered email address to receive a password reset token.
                </p>
              </div>

              <div>
                <label htmlFor="fp-email" className="block text-sm font-medium text-slate-700">
                  Email address
                </label>
                <div className="relative mt-1.5">
                  <Mail className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" />
                  <input
                    id="fp-email"
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="you@example.com"
                    className="w-full rounded-xl border border-slate-300 py-2.5 pl-10 pr-3 text-sm text-slate-900 focus:border-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={loading}
                className="flex w-full items-center justify-center rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-700 disabled:opacity-60"
              >
                {loading ? 'Sending request...' : 'Send Reset Token'}
              </button>
            </form>
          ) : (
            <form onSubmit={handleResetPassword} className="space-y-4">
              <div>
                <h2 className="text-lg font-bold text-slate-900">Reset your password</h2>
                <p className="mt-1 text-xs text-slate-500">
                  Enter the reset token from your email and choose a new password.
                </p>
              </div>

              <div>
                <label htmlFor="rp-token" className="block text-sm font-medium text-slate-700">
                  Reset Token
                </label>
                <div className="relative mt-1.5">
                  <KeyRound className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" />
                  <input
                    id="rp-token"
                    type="text"
                    required
                    value={token}
                    onChange={(e) => setToken(e.target.value)}
                    placeholder="Paste reset token"
                    className="w-full rounded-xl border border-slate-300 py-2.5 pl-10 pr-3 text-sm text-slate-900 focus:border-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
                  />
                </div>
              </div>

              <div>
                <label htmlFor="rp-password" className="block text-sm font-medium text-slate-700">
                  New Password
                </label>
                <input
                  id="rp-password"
                  type="password"
                  required
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2.5 text-sm focus:border-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
                />
              </div>

              <div>
                <label htmlFor="rp-confirm" className="block text-sm font-medium text-slate-700">
                  Confirm New Password
                </label>
                <input
                  id="rp-confirm"
                  type="password"
                  required
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2.5 text-sm focus:border-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
                />
              </div>

              <button
                type="submit"
                disabled={loading}
                className="flex w-full items-center justify-center rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-700 disabled:opacity-60"
              >
                {loading ? 'Updating password...' : 'Reset Password'}
              </button>
            </form>
          )}

          <p className="mt-6 text-center text-sm text-slate-600">
            Remember your password?{' '}
            <Link to="/login" className="font-semibold text-emerald-600 hover:text-emerald-700">
              Back to Sign in
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}

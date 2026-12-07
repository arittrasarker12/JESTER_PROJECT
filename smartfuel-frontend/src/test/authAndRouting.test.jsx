import { describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { AuthProvider } from '../context/AuthContext';
import { AppRoutes } from '../App';
import { authService } from '../services/authService';
import { adminService } from '../services/adminService';
import { customerService } from '../services/customerService';
import { TOKEN_STORAGE_KEY, USER_STORAGE_KEY } from '../services/apiClient';

vi.mock('../services/authService', () => ({
  authService: {
    login: vi.fn(),
    register: vi.fn(),
    getCurrentUser: vi.fn(),
    forgotPassword: vi.fn(),
    resetPassword: vi.fn(),
  },
}));

vi.mock('../services/customerService', () => ({
  customerService: {
    getDashboardSummary: vi.fn().mockResolvedValue({}),
    getOfficialPrices: vi.fn().mockResolvedValue([]),
    getStockSummary: vi.fn().mockResolvedValue({ by_grade: [] }),
    getRecommendations: vi.fn().mockResolvedValue([]),
    getRefuelingReminders: vi.fn().mockResolvedValue([]),
  },
}));

vi.mock('../services/adminService', () => ({
  adminService: {
    getDashboard: vi.fn().mockResolvedValue({}),
    getOfficialPrices: vi.fn().mockResolvedValue([]),
  },
}));

describe('Authentication & Role-Based Routing', () => {
  it('logs in a customer and redirects to /customer', async () => {
    const user = userEvent.setup();
    authService.login.mockResolvedValueOnce({
      access_token: 'jwt-customer-123',
      user: { id: 1, full_name: 'Rafi Customer', email: 'rafi@example.com', role: 'customer' },
    });
    authService.getCurrentUser.mockResolvedValueOnce({
      id: 1,
      full_name: 'Rafi Customer',
      email: 'rafi@example.com',
      role: 'customer',
    });

    render(
      <MemoryRouter initialEntries={['/login']}>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </MemoryRouter>
    );

    await user.type(screen.getByLabelText(/email address/i), 'rafi@example.com');
    await user.type(screen.getByLabelText(/password/i), 'secret123');
    await user.click(screen.getByRole('button', { name: /sign in/i }));

    await waitFor(() => {
      expect(screen.getByText('Customer Dashboard')).toBeInTheDocument();
    });
    expect(localStorage.getItem(TOKEN_STORAGE_KEY)).toBe('jwt-customer-123');
  });

  it('shows error banner when login fails', async () => {
    const user = userEvent.setup();
    authService.login.mockRejectedValueOnce({
      response: { data: { detail: 'Incorrect email or password' } },
    });

    render(
      <MemoryRouter initialEntries={['/login']}>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </MemoryRouter>
    );

    await user.type(screen.getByLabelText(/email address/i), 'bad@example.com');
    await user.type(screen.getByLabelText(/password/i), 'wrongpass');
    await user.click(screen.getByRole('button', { name: /sign in/i }));

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('Incorrect email or password');
    });
  });

  it('supports station manager registration with station fields', async () => {
    const user = userEvent.setup();
    authService.register.mockResolvedValueOnce({
      message: 'Station registration submitted for admin verification.',
    });

    render(
      <MemoryRouter initialEntries={['/register']}>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </MemoryRouter>
    );

    await user.selectOptions(screen.getByLabelText(/account role/i), 'station_manager');
    expect(screen.getByLabelText(/station name/i)).toBeInTheDocument();

    await user.type(screen.getByLabelText(/full name/i), 'Tariq Manager');
    await user.type(screen.getByLabelText(/phone number/i), '01711112222');
    await user.type(screen.getByLabelText(/email address/i), 'tariq@station.com');
    await user.type(screen.getByLabelText(/^password$/i), 'password123');
    await user.type(screen.getByLabelText(/confirm password/i), 'password123');
    await user.type(screen.getByLabelText(/station name/i), 'Padma Energy');
    await user.type(screen.getByLabelText(/license number/i), 'LIC-909');
    await user.type(screen.getByLabelText(/station address/i), 'Gulshan 2, Dhaka');
    await user.type(screen.getByLabelText(/latitude/i), '23.79');
    await user.type(screen.getByLabelText(/longitude/i), '90.41');

    await user.click(screen.getByRole('button', { name: /register/i }));

    await waitFor(() => {
      expect(authService.register).toHaveBeenCalledWith(
        expect.objectContaining({
          role: 'station_manager',
          station: expect.objectContaining({
            name: 'Padma Energy',
            license_number: 'LIC-909',
          }),
        })
      );
    });
    expect(
      screen.getByText(/Station registration submitted for admin verification/i)
    ).toBeInTheDocument();
  });

  it('blocks customer from accessing /admin and redirects to /customer', async () => {
    localStorage.setItem(TOKEN_STORAGE_KEY, 'jwt-cust');
    localStorage.setItem(
      USER_STORAGE_KEY,
      JSON.stringify({ id: 2, full_name: 'Nadia', email: 'nadia@test.com', role: 'customer' })
    );
    authService.getCurrentUser.mockResolvedValueOnce({
      id: 2,
      full_name: 'Nadia',
      email: 'nadia@test.com',
      role: 'customer',
    });

    render(
      <MemoryRouter initialEntries={['/admin']}>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Customer Dashboard')).toBeInTheDocument();
    });
    expect(adminService.getDashboard).not.toHaveBeenCalled();
    expect(customerService.getDashboardSummary).toHaveBeenCalled();
  });

  it('supports admin registration with optional invite code', async () => {
    const user = userEvent.setup();
    authService.register.mockResolvedValueOnce({
      access_token: 'jwt-admin-new',
      user: { id: 9, full_name: 'Admin User', email: 'newadmin@smartfuel.com', role: 'admin' },
    });

    render(
      <MemoryRouter initialEntries={['/register']}>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </MemoryRouter>
    );

    await user.selectOptions(screen.getByLabelText(/account role/i), 'admin');
    expect(screen.getByLabelText(/admin invite code/i)).toBeInTheDocument();

    await user.type(screen.getByLabelText(/full name/i), 'Admin User');
    await user.type(screen.getByLabelText(/phone number/i), '01722223333');
    await user.type(screen.getByLabelText(/email address/i), 'newadmin@smartfuel.com');
    await user.type(screen.getByLabelText(/^password$/i), 'adminpass123');
    await user.type(screen.getByLabelText(/confirm password/i), 'adminpass123');
    await user.type(screen.getByLabelText(/admin invite code/i), 'SF-ADMIN-2026');

    await user.click(screen.getByRole('button', { name: /register/i }));

    await waitFor(() => {
      expect(authService.register).toHaveBeenCalledWith(
        expect.objectContaining({
          role: 'admin',
          admin_invite_code: 'SF-ADMIN-2026',
        })
      );
    });
  });

  it('navigates from login to forgot password, requests token, and resets password', async () => {
    const user = userEvent.setup();
    authService.forgotPassword.mockResolvedValueOnce({
      message: 'Reset token generated.',
      reset_token: 'reset-tok-777',
    });
    authService.resetPassword.mockResolvedValueOnce({
      message: 'Password updated successfully.',
    });

    render(
      <MemoryRouter initialEntries={['/login']}>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </MemoryRouter>
    );

    await user.click(screen.getByRole('link', { name: /forgot password\?/i }));
    await waitFor(() => {
      expect(screen.getByText(/forgot your password\?/i)).toBeInTheDocument();
    });

    await user.type(screen.getByLabelText(/email address/i), 'rafi@example.com');
    await user.click(screen.getByRole('button', { name: /send reset token/i }));

    await waitFor(() => {
      expect(authService.forgotPassword).toHaveBeenCalledWith({ email: 'rafi@example.com' });
    });

    expect(screen.getByLabelText(/reset token/i)).toHaveValue('reset-tok-777');
    await user.type(screen.getByLabelText(/^new password$/i), 'newpass123');
    await user.type(screen.getByLabelText(/confirm new password/i), 'newpass123');
    await user.click(screen.getByRole('button', { name: /reset password/i }));

    await waitFor(() => {
      expect(authService.resetPassword).toHaveBeenCalledWith({
        token: 'reset-tok-777',
        new_password: 'newpass123',
      });
    });
    expect(screen.getByText(/Password updated successfully/i)).toBeInTheDocument();
  });
});

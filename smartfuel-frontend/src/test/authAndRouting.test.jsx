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
});

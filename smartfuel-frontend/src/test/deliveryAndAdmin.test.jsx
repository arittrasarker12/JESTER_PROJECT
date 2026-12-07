import { describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { AuthProvider } from '../context/AuthContext';
import { AppRoutes } from '../App';
import { authService } from '../services/authService';
import { deliveryService } from '../services/deliveryService';
import { adminService } from '../services/adminService';
import { TOKEN_STORAGE_KEY, USER_STORAGE_KEY } from '../services/apiClient';

vi.mock('../services/authService', () => ({
  authService: { getCurrentUser: vi.fn() },
}));

vi.mock('../services/deliveryService', () => ({
  deliveryService: {
    getDashboard: vi.fn(),
    updateAvailabilityStatus: vi.fn(),
    getAvailableRequests: vi.fn(),
    acceptRequest: vi.fn(),
    getActiveDeliveries: vi.fn(),
    updateDeliveryStatus: vi.fn(),
    getDeliveryHistory: vi.fn(),
  },
}));

vi.mock('../services/adminService', () => ({
  adminService: {
    getDashboard: vi.fn(),
    getStationRegistrations: vi.fn(),
    verifyStation: vi.fn(),
    rejectStation: vi.fn(),
    getDeliveryPartners: vi.fn(),
    verifyDeliveryPartner: vi.fn(),
    rejectDeliveryPartner: vi.fn(),
    getOfficialPrices: vi.fn(),
    updateOfficialPrice: vi.fn(),
    getSettings: vi.fn(),
    updateSettings: vi.fn(),
    getMonitoringData: vi.fn(),
  },
}));

describe('Delivery Partner & Admin Interfaces', () => {
  it('toggles delivery partner status and updates active delivery status', async () => {
    const user = userEvent.setup();
    const partner = { id: 30, full_name: 'Hasan Rider', email: 'hasan@dp.com', role: 'delivery_partner' };
    localStorage.setItem(TOKEN_STORAGE_KEY, 'jwt-dp');
    localStorage.setItem(USER_STORAGE_KEY, JSON.stringify(partner));
    authService.getCurrentUser.mockResolvedValue(partner);

    deliveryService.getDashboard.mockResolvedValue({
      availability_status: 'Offline',
      available_requests_count: 3,
      completed_deliveries_count: 14,
    });
    deliveryService.getActiveDeliveries.mockResolvedValue([
      {
        id: 701,
        status: 'Accepted',
        fuel_grade: 'Petrol 92',
        quantity_liters: 12,
        station_name: 'Padma Pump',
        station_address: 'Tejgaon, Dhaka',
        customer_name: 'Imran',
        delivery_address: 'Farmgate, Dhaka',
      },
    ]);
    deliveryService.updateAvailabilityStatus.mockResolvedValue({ status: 'Available' });
    deliveryService.updateDeliveryStatus.mockResolvedValue({ status: 'Delivered' });

    const { unmount } = render(
      <MemoryRouter initialEntries={['/delivery']}>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Delivery #701')).toBeInTheDocument();
    });

    await user.click(screen.getByRole('button', { name: /set available/i }));
    await waitFor(() => {
      expect(deliveryService.updateAvailabilityStatus).toHaveBeenCalledWith('Available');
    });

    await user.click(screen.getByRole('button', { name: /mark delivered/i }));
    await waitFor(() => {
      expect(deliveryService.updateDeliveryStatus).toHaveBeenCalledWith(701, 'Delivered');
    });
    unmount();

    // Available requests page
    deliveryService.getAvailableRequests.mockResolvedValue([
      {
        id: 702,
        fuel_grade: 'Diesel',
        quantity_liters: 20,
        station_name: 'Jamuna Station',
        station_address: 'Motijheel',
        delivery_address: 'Wari',
      },
    ]);
    deliveryService.acceptRequest.mockResolvedValue({ ok: true });

    render(
      <MemoryRouter initialEntries={['/delivery/requests']}>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Request #702')).toBeInTheDocument();
    });
    await user.click(screen.getByRole('button', { name: /accept delivery request/i }));
    await waitFor(() => {
      expect(deliveryService.acceptRequest).toHaveBeenCalledWith(702);
    });
  });

  it('allows Admin to verify stations/partners, update official prices/settings, and monitor orders', async () => {
    const user = userEvent.setup();
    const admin = { id: 1, full_name: 'Super Admin', email: 'admin@smartfuel.com', role: 'admin' };
    localStorage.setItem(TOKEN_STORAGE_KEY, 'jwt-admin');
    localStorage.setItem(USER_STORAGE_KEY, JSON.stringify(admin));
    authService.getCurrentUser.mockResolvedValue(admin);

    adminService.getStationRegistrations.mockResolvedValue([
      {
        id: 88,
        name: 'Meghna Fuels',
        address: 'Mohakhali',
        license_number: 'REG-88',
        verification_status: 'Pending',
      },
    ]);
    adminService.getDeliveryPartners.mockResolvedValue([
      {
        id: 99,
        full_name: 'Kabir Rider',
        email: 'kabir@dp.com',
        phone: '01811111111',
        vehicle_type: 'Motorcycle',
        vehicle_number: 'DHK-LA-9999',
        driving_license: 'DL-99',
        verification_status: 'Pending',
      },
    ]);
    adminService.verifyStation.mockResolvedValue({ status: 'Verified' });
    adminService.verifyDeliveryPartner.mockResolvedValue({ status: 'Verified' });

    const { unmount } = render(
      <MemoryRouter initialEntries={['/admin/verifications']}>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Meghna Fuels')).toBeInTheDocument();
    });
    await user.click(screen.getByRole('button', { name: /verify station/i }));
    await waitFor(() => {
      expect(adminService.verifyStation).toHaveBeenCalledWith(88);
    });

    await user.click(screen.getByRole('button', { name: /delivery partners/i }));
    await user.click(screen.getByRole('button', { name: /verify partner/i }));
    await waitFor(() => {
      expect(adminService.verifyDeliveryPartner).toHaveBeenCalledWith(99);
    });
    unmount();

    // Prices & settings
    adminService.getOfficialPrices.mockResolvedValue([
      { fuel_grade: 'Petrol 92', price_per_liter: 125, updated_at: new Date().toISOString() },
    ]);
    adminService.getSettings.mockResolvedValue({
      low_stock_threshold_liters: 500,
      stale_stock_hours: 6,
      delivery_fee: 50,
      max_delivery_distance_km: 25,
      max_order_liters: 100,
    });
    adminService.updateOfficialPrice.mockResolvedValue({ ok: true });
    adminService.updateSettings.mockResolvedValue({ ok: true });

    const { unmount: unmountSettings } = render(
      <MemoryRouter initialEntries={['/admin/settings']}>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByLabelText(/petrol 92 official price/i)).toBeInTheDocument();
    });
    const petrolInput = screen.getByLabelText(/petrol 92 official price/i);
    await user.clear(petrolInput);
    await user.type(petrolInput, '130');
    await user.click(screen.getAllByRole('button', { name: /^save$/i })[0]);
    await waitFor(() => {
      expect(adminService.updateOfficialPrice).toHaveBeenCalledWith('Petrol 92', 130);
    });

    await user.click(screen.getByRole('button', { name: /save settings/i }));
    await waitFor(() => {
      expect(adminService.updateSettings).toHaveBeenCalled();
    });
    unmountSettings();

    // Monitoring
    adminService.getMonitoringData.mockResolvedValue([
      {
        id: 500,
        customer_name: 'Zara',
        station_name: 'Meghna Fuels',
        delivery_partner_name: 'Kabir Rider',
        fuel_grade: 'Petrol 92',
        quantity_liters: 10,
        status: 'In Transit',
        created_at: new Date().toISOString(),
      },
    ]);

    render(
      <MemoryRouter initialEntries={['/admin/monitoring']}>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('#500')).toBeInTheDocument();
    });
    expect(screen.getByText('Kabir Rider')).toBeInTheDocument();
  });
});

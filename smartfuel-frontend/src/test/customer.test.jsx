import { describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { AuthProvider } from '../context/AuthContext';
import { AppRoutes } from '../App';
import { authService } from '../services/authService';
import { customerService } from '../services/customerService';
import { TOKEN_STORAGE_KEY, USER_STORAGE_KEY } from '../services/apiClient';

vi.mock('../components/map/StationMap', () => ({
  default: ({ stations }) => (
    <div data-testid="mock-leaflet-map">Map Stations: {stations.length}</div>
  ),
}));

vi.mock('../services/authService', () => ({
  authService: {
    getCurrentUser: vi.fn(),
  },
}));

vi.mock('../services/customerService', () => ({
  customerService: {
    getDashboardSummary: vi.fn(),
    getOfficialPrices: vi.fn(),
    getStockSummary: vi.fn(),
    getRecommendations: vi.fn(),
    getRefuelingReminders: vi.fn(),
    getVerifiedStations: vi.fn(),
    getVehicles: vi.fn(),
    registerVehicle: vi.fn(),
    getFillUpHistory: vi.fn(),
    recordFillUp: vi.fn(),
    rateStation: vi.fn(),
    getOrders: vi.fn(),
    placeDeliveryOrder: vi.fn(),
    cancelOrder: vi.fn(),
  },
}));

function setupCustomerSession() {
  const user = { id: 10, full_name: 'Ayesha', email: 'ayesha@test.com', role: 'customer' };
  localStorage.setItem(TOKEN_STORAGE_KEY, 'jwt-customer');
  localStorage.setItem(USER_STORAGE_KEY, JSON.stringify(user));
  authService.getCurrentUser.mockResolvedValue(user);
}

describe('Customer Interface', () => {
  it('displays official prices, stale (>6h) stock badge, and AI Prediction labels on dashboard', async () => {
    setupCustomerSession();
    const eightHoursAgo = new Date(Date.now() - 8 * 60 * 60 * 1000).toISOString();

    customerService.getDashboardSummary.mockResolvedValue({
      verified_stations_count: 12,
      active_orders_count: 1,
      vehicles_count: 2,
    });
    customerService.getOfficialPrices.mockResolvedValue([
      { fuel_grade: 'Petrol 92', price_per_liter: 125, updated_at: new Date().toISOString() },
    ]);
    customerService.getStockSummary.mockResolvedValue({
      by_grade: [
        {
          fuel_grade: 'Petrol 92',
          available_count: 8,
          low_count: 2,
          out_count: 1,
          unknown_count: 1,
          last_updated_at: eightHoursAgo,
        },
      ],
    });
    customerService.getRecommendations.mockResolvedValue([
      {
        station_id: 5,
        station_name: 'Green Pump Gulshan',
        predicted_status: 'Available',
        reason: 'High stock stability',
        rating: 4.8,
        distance_km: 2.3,
        last_updated_at: new Date().toISOString(),
      },
    ]);
    customerService.getRefuelingReminders.mockResolvedValue([
      {
        id: 1,
        vehicle_name: 'Honda Civic',
        fuel_grade: 'Octane 95',
        predicted_days_left: 2,
        message: 'Refuel recommended within 2 days',
      },
    ]);

    render(
      <MemoryRouter initialEntries={['/customer']}>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Green Pump Gulshan')).toBeInTheDocument();
    });
    expect(screen.getByText(/125\.00 BDT \/ L/)).toBeInTheDocument();
    expect(screen.getAllByText('Prediction').length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText(/Stale \(>6h\)/)).toBeInTheDocument();
  });

  it('filters stations, opens COD order modal (no online payment), and rates a station', async () => {
    setupCustomerSession();
    const user = userEvent.setup();

    customerService.getOfficialPrices.mockResolvedValue([
      { fuel_grade: 'Petrol 92', price_per_liter: 125, updated_at: new Date().toISOString() },
    ]);
    customerService.getVerifiedStations.mockResolvedValue([
      {
        id: 1,
        name: 'Banani Fuel Hub',
        address: 'Road 11, Banani',
        latitude: 23.7937,
        longitude: 90.4066,
        distance_km: 3.1,
        average_rating: 4.6,
        last_updated_at: new Date().toISOString(),
        fuels: [{ fuel_grade: 'Petrol 92', status: 'Available', quantity_liters: 3000 }],
      },
      {
        id: 2,
        name: 'Uttara Diesel Point',
        address: 'Sector 7, Uttara',
        latitude: 23.8759,
        longitude: 90.3795,
        distance_km: 18.5,
        average_rating: 4.1,
        last_updated_at: new Date().toISOString(),
        fuels: [{ fuel_grade: 'Diesel', status: 'Low', quantity_liters: 400 }],
      },
    ]);
    customerService.placeDeliveryOrder.mockResolvedValue({ id: 99, status: 'Pending' });
    customerService.rateStation.mockResolvedValue({ ok: true });

    render(
      <MemoryRouter initialEntries={['/customer/stations']}>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Banani Fuel Hub')).toBeInTheDocument();
    });
    expect(screen.getByText('Uttara Diesel Point')).toBeInTheDocument();

    // Filter by Petrol 92
    await user.selectOptions(screen.getByLabelText(/fuel grade/i), 'Petrol 92');
    await waitFor(() => {
      expect(screen.queryByText('Uttara Diesel Point')).not.toBeInTheDocument();
    });

    // Place Cash on Delivery order
    await user.click(screen.getByRole('button', { name: /order delivery/i }));
    expect(screen.getByText(/Cash on Delivery/i)).toBeInTheDocument();
    await user.type(screen.getByLabelText(/delivery address/i), 'House 5, Banani');
    await user.click(screen.getByRole('button', { name: /confirm order/i }));

    await waitFor(() => {
      expect(customerService.placeDeliveryOrder).toHaveBeenCalledWith(
        expect.objectContaining({
          station_id: 1,
          payment_method: 'cash_on_delivery',
          delivery_address: 'House 5, Banani',
        })
      );
    });

    // Rate station
    await user.click(screen.getByRole('button', { name: /rate station/i }));
    await user.type(screen.getByLabelText(/review comment/i), 'Accurate stock levels');
    await user.click(screen.getByRole('button', { name: /submit rating/i }));

    await waitFor(() => {
      expect(customerService.rateStation).toHaveBeenCalledWith(1, {
        rating: 5,
        comment: 'Accurate stock levels',
      });
    });
  });

  it('registers a vehicle, records fill-up, and cancels a pending order', async () => {
    setupCustomerSession();
    const user = userEvent.setup();

    customerService.getVehicles.mockResolvedValue([]);
    customerService.getFillUpHistory.mockResolvedValue([]);
    customerService.getRefuelingReminders.mockResolvedValue([]);
    customerService.registerVehicle.mockResolvedValue({ id: 7 });

    const { unmount } = render(
      <MemoryRouter initialEntries={['/customer/vehicles']}>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByLabelText(/vehicle model/i)).toBeInTheDocument();
    });

    await user.type(screen.getByLabelText(/vehicle model/i), 'Mazda Axela');
    await user.type(screen.getByLabelText(/plate number/i), 'DHK-GA-5511');
    await user.type(screen.getByLabelText(/tank \(liters\)/i), '45');
    await user.type(screen.getByLabelText(/avg km\/l/i), '14');
    await user.click(screen.getByRole('button', { name: /register vehicle/i }));

    await waitFor(() => {
      expect(customerService.registerVehicle).toHaveBeenCalledWith(
        expect.objectContaining({ name: 'Mazda Axela', plate_number: 'DHK-GA-5511' })
      );
    });
    unmount();

    // Test order cancellation
    customerService.getOrders.mockResolvedValue([
      {
        id: 301,
        station_name: 'Banani Fuel Hub',
        fuel_grade: 'Petrol 92',
        quantity_liters: 15,
        delivery_address: 'Banani Road 4',
        status: 'Pending',
        created_at: new Date().toISOString(),
      },
    ]);
    customerService.getVerifiedStations.mockResolvedValue([{ id: 1, name: 'Banani Fuel Hub' }]);
    customerService.cancelOrder.mockResolvedValue({ status: 'Cancelled' });

    render(
      <MemoryRouter initialEntries={['/customer/orders']}>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Order #301')).toBeInTheDocument();
    });
    await user.click(screen.getByRole('button', { name: /cancel order/i }));

    await waitFor(() => {
      expect(customerService.cancelOrder).toHaveBeenCalledWith(301, 'Cancelled by customer');
    });
  });
});

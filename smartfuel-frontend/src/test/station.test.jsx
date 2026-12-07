import { describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { AuthProvider } from '../context/AuthContext';
import { AppRoutes } from '../App';
import { authService } from '../services/authService';
import { stationService } from '../services/stationService';
import { TOKEN_STORAGE_KEY, USER_STORAGE_KEY } from '../services/apiClient';

vi.mock('../services/authService', () => ({
  authService: { getCurrentUser: vi.fn() },
}));

vi.mock('../services/stationService', () => ({
  stationService: {
    getDashboard: vi.fn(),
    getInventory: vi.fn(),
    updateInventory: vi.fn(),
    getSales: vi.fn(),
    recordSale: vi.fn(),
    getIncomingOrders: vi.fn(),
    acceptOrder: vi.fn(),
    rejectOrder: vi.fn(),
    markOrderReady: vi.fn(),
    getDemandForecasts: vi.fn(),
    getStockOutAlerts: vi.fn(),
  },
}));

function setupStationSession() {
  const user = { id: 20, full_name: 'Karim', email: 'karim@station.com', role: 'station_manager' };
  localStorage.setItem(TOKEN_STORAGE_KEY, 'jwt-station');
  localStorage.setItem(USER_STORAGE_KEY, JSON.stringify(user));
  authService.getCurrentUser.mockResolvedValue(user);
}

describe('Station Manager Interface', () => {
  it('displays forecasts and stock-out alerts with Prediction badges on Station Dashboard', async () => {
    setupStationSession();
    stationService.getDashboard.mockResolvedValue({
      station_name: 'Metro Fuel Station',
      today_sales_amount: 45000,
      today_sales_liters: 360,
      pending_orders_count: 2,
    });
    stationService.getInventory.mockResolvedValue([
      {
        fuel_grade: 'Petrol 92',
        quantity_liters: 1200,
        status: 'Available',
        updated_at: new Date().toISOString(),
      },
    ]);
    stationService.getDemandForecasts.mockResolvedValue([
      { fuel_grade: 'Petrol 92', horizon: 'Next 24h', predicted_demand_liters: 950, confidence: 'High' },
    ]);
    stationService.getStockOutAlerts.mockResolvedValue([
      { id: 1, fuel_grade: 'Diesel', predicted_hours_until_empty: 5, message: 'Diesel low in 5 hours' },
    ]);

    render(
      <MemoryRouter initialEntries={['/station']}>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Metro Fuel Station')).toBeInTheDocument();
    });
    expect(screen.getByText(/950 L/)).toBeInTheDocument();
    expect(screen.getByText('Diesel low in 5 hours')).toBeInTheDocument();
    expect(screen.getAllByText('Prediction').length).toBeGreaterThanOrEqual(2);
  });

  it('updates fuel inventory and records sales', async () => {
    setupStationSession();
    const user = userEvent.setup();
    stationService.getInventory.mockResolvedValue([
      { fuel_grade: 'Petrol 92', quantity_liters: 1000, status: 'Available', updated_at: new Date().toISOString() },
    ]);
    stationService.updateInventory.mockResolvedValue({ ok: true });

    const { unmount } = render(
      <MemoryRouter initialEntries={['/station/inventory']}>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByLabelText(/current quantity/i)).toBeInTheDocument();
    });
    await user.type(screen.getByLabelText(/current quantity/i), '2500');
    await user.click(screen.getByRole('button', { name: /save inventory/i }));

    await waitFor(() => {
      expect(stationService.updateInventory).toHaveBeenCalledWith('Petrol 92', {
        quantity_liters: 2500,
        status: 'Available',
      });
    });
    unmount();

    stationService.getSales.mockResolvedValue([]);
    stationService.recordSale.mockResolvedValue({ id: 55 });

    render(
      <MemoryRouter initialEntries={['/station/sales']}>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByLabelText(/liters sold/i)).toBeInTheDocument();
    });
    await user.type(screen.getByLabelText(/liters sold/i), '20');
    await user.type(screen.getByLabelText(/total amount/i), '2500');
    await user.click(screen.getByRole('button', { name: /record sale/i }));

    await waitFor(() => {
      expect(stationService.recordSale).toHaveBeenCalledWith(
        expect.objectContaining({ fuel_grade: 'Petrol 92', liters_sold: 20, total_amount: 2500 })
      );
    });
  });

  it('accepts pending orders and marks accepted orders Ready for Pickup', async () => {
    setupStationSession();
    const user = userEvent.setup();
    stationService.getIncomingOrders.mockResolvedValue([
      {
        id: 401,
        customer_name: 'Nabil',
        delivery_address: 'Mirpur 10',
        fuel_grade: 'Octane 95',
        quantity_liters: 10,
        status: 'Pending',
        created_at: new Date().toISOString(),
      },
      {
        id: 402,
        customer_name: 'Sadia',
        delivery_address: 'Banani',
        fuel_grade: 'Diesel',
        quantity_liters: 25,
        status: 'Accepted',
        created_at: new Date().toISOString(),
      },
    ]);
    stationService.acceptOrder.mockResolvedValue({ status: 'Accepted' });
    stationService.markOrderReady.mockResolvedValue({ status: 'Ready for Pickup' });

    render(
      <MemoryRouter initialEntries={['/station/orders']}>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Order #401')).toBeInTheDocument();
    });
    await user.click(screen.getByRole('button', { name: /accept order/i }));
    await waitFor(() => {
      expect(stationService.acceptOrder).toHaveBeenCalledWith(401);
    });

    await user.click(screen.getByRole('button', { name: /mark ready for pickup/i }));
    await waitFor(() => {
      expect(stationService.markOrderReady).toHaveBeenCalledWith(402);
    });
  });
});

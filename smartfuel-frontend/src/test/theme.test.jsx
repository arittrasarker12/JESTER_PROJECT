import { describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { AuthProvider } from '../context/AuthContext';
import { AppRoutes } from '../App';
import { THEME_STORAGE_KEY } from '../context/ThemeContext';
import { authService } from '../services/authService';
import { customerService } from '../services/customerService';
import { TOKEN_STORAGE_KEY, USER_STORAGE_KEY } from '../services/apiClient';

vi.mock('../services/authService', () => ({
  authService: {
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

describe('Dark Mode Toggle & Persistence', () => {
  it('toggles dark mode on LoginPage and persists preference in localStorage', async () => {
    const user = userEvent.setup();

    render(
      <MemoryRouter initialEntries={['/login']}>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </MemoryRouter>
    );

    const toggleBtn = screen.getByRole('button', { name: /switch to dark mode/i });
    expect(document.documentElement.classList.contains('dark')).toBe(false);

    await user.click(toggleBtn);
    expect(document.documentElement.classList.contains('dark')).toBe(true);
    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe('dark');

    const lightBtn = screen.getByRole('button', { name: /switch to light mode/i });
    await user.click(lightBtn);
    expect(document.documentElement.classList.contains('dark')).toBe(false);
    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe('light');
  });

  it('restores saved dark theme and renders toggle inside DashboardLayout', async () => {
    localStorage.setItem(THEME_STORAGE_KEY, 'dark');
    const userObj = { id: 1, full_name: 'Rafi', email: 'rafi@test.com', role: 'customer' };
    localStorage.setItem(TOKEN_STORAGE_KEY, 'jwt-cust');
    localStorage.setItem(USER_STORAGE_KEY, JSON.stringify(userObj));
    authService.getCurrentUser.mockResolvedValue(userObj);

    render(
      <MemoryRouter initialEntries={['/customer']}>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Customer Dashboard')).toBeInTheDocument();
    });
    expect(document.documentElement.classList.contains('dark')).toBe(true);
    expect(screen.getByRole('button', { name: /switch to light mode/i })).toBeInTheDocument();
  });
});

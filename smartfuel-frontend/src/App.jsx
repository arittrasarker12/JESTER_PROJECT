import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import { ThemeProvider } from './context/ThemeContext';
import ProtectedRoute from './components/layout/ProtectedRoute';
import { USER_ROLES } from './utils/constants';

import LoginPage from './pages/auth/LoginPage';
import RegisterPage from './pages/auth/RegisterPage';
import ForgotPasswordPage from './pages/auth/ForgotPasswordPage';

import CustomerDashboard from './pages/customer/CustomerDashboard';
import StationExplorerPage from './pages/customer/StationExplorerPage';
import VehiclesPage from './pages/customer/VehiclesPage';
import CustomerOrdersPage from './pages/customer/CustomerOrdersPage';

import StationDashboard from './pages/station/StationDashboard';
import InventoryPage from './pages/station/InventoryPage';
import SalesPage from './pages/station/SalesPage';
import StationOrdersPage from './pages/station/StationOrdersPage';

import DeliveryDashboard from './pages/delivery/DeliveryDashboard';
import DeliveryRequestsPage from './pages/delivery/DeliveryRequestsPage';
import DeliveryHistoryPage from './pages/delivery/DeliveryHistoryPage';

import AdminDashboard from './pages/admin/AdminDashboard';
import VerificationsPage from './pages/admin/VerificationsPage';
import PricingSettingsPage from './pages/admin/PricingSettingsPage';
import MonitoringPage from './pages/admin/MonitoringPage';

function RootRedirect() {
  const { isAuthenticated, user, getHomePath } = useAuth();
  if (!isAuthenticated || !user) {
    return <Navigate to="/login" replace />;
  }
  return <Navigate to={getHomePath(user.role)} replace />;
}

export function AppRoutes() {
  return (
    <ThemeProvider>
      <Routes>
      <Route path="/" element={<RootRedirect />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route path="/reset-password" element={<ForgotPasswordPage initialStep="reset" />} />

      {/* Customer Routes */}
      <Route
        path="/customer"
        element={
          <ProtectedRoute allowedRoles={[USER_ROLES.CUSTOMER]}>
            <CustomerDashboard />
          </ProtectedRoute>
        }
      />
      <Route
        path="/customer/stations"
        element={
          <ProtectedRoute allowedRoles={[USER_ROLES.CUSTOMER]}>
            <StationExplorerPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/customer/vehicles"
        element={
          <ProtectedRoute allowedRoles={[USER_ROLES.CUSTOMER]}>
            <VehiclesPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/customer/orders"
        element={
          <ProtectedRoute allowedRoles={[USER_ROLES.CUSTOMER]}>
            <CustomerOrdersPage />
          </ProtectedRoute>
        }
      />

      {/* Station Manager Routes */}
      <Route
        path="/station"
        element={
          <ProtectedRoute allowedRoles={[USER_ROLES.STATION_MANAGER]}>
            <StationDashboard />
          </ProtectedRoute>
        }
      />
      <Route
        path="/station/inventory"
        element={
          <ProtectedRoute allowedRoles={[USER_ROLES.STATION_MANAGER]}>
            <InventoryPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/station/sales"
        element={
          <ProtectedRoute allowedRoles={[USER_ROLES.STATION_MANAGER]}>
            <SalesPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/station/orders"
        element={
          <ProtectedRoute allowedRoles={[USER_ROLES.STATION_MANAGER]}>
            <StationOrdersPage />
          </ProtectedRoute>
        }
      />

      {/* Delivery Partner Routes */}
      <Route
        path="/delivery"
        element={
          <ProtectedRoute allowedRoles={[USER_ROLES.DELIVERY_PARTNER]}>
            <DeliveryDashboard />
          </ProtectedRoute>
        }
      />
      <Route
        path="/delivery/requests"
        element={
          <ProtectedRoute allowedRoles={[USER_ROLES.DELIVERY_PARTNER]}>
            <DeliveryRequestsPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/delivery/history"
        element={
          <ProtectedRoute allowedRoles={[USER_ROLES.DELIVERY_PARTNER]}>
            <DeliveryHistoryPage />
          </ProtectedRoute>
        }
      />

      {/* Admin Routes */}
      <Route
        path="/admin"
        element={
          <ProtectedRoute allowedRoles={[USER_ROLES.ADMIN]}>
            <AdminDashboard />
          </ProtectedRoute>
        }
      />
      <Route
        path="/admin/verifications"
        element={
          <ProtectedRoute allowedRoles={[USER_ROLES.ADMIN]}>
            <VerificationsPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/admin/settings"
        element={
          <ProtectedRoute allowedRoles={[USER_ROLES.ADMIN]}>
            <PricingSettingsPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/admin/monitoring"
        element={
          <ProtectedRoute allowedRoles={[USER_ROLES.ADMIN]}>
            <MonitoringPage />
          </ProtectedRoute>
        }
      />

      <Route path="*" element={<RootRedirect />} />
      </Routes>
    </ThemeProvider>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </BrowserRouter>
  );
}

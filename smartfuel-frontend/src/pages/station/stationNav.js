import { ClipboardList, Fuel, LayoutDashboard, Receipt } from 'lucide-react';

export const STATION_NAV_ITEMS = [
  { to: '/station', label: 'Dashboard & Forecasts', icon: LayoutDashboard, end: true },
  { to: '/station/inventory', label: 'Fuel Inventory', icon: Fuel },
  { to: '/station/sales', label: 'Fuel Sales', icon: Receipt },
  { to: '/station/orders', label: 'Incoming Orders', icon: ClipboardList },
];

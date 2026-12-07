import { Car, LayoutDashboard, MapPin, ShoppingBag } from 'lucide-react';

export const CUSTOMER_NAV_ITEMS = [
  { to: '/customer', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/customer/stations', label: 'Station Map & Stock', icon: MapPin },
  { to: '/customer/vehicles', label: 'Vehicles & Reminders', icon: Car },
  { to: '/customer/orders', label: 'Delivery Orders', icon: ShoppingBag },
];

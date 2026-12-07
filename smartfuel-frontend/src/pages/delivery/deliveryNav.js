import { History, LayoutDashboard, PackagePlus } from 'lucide-react';

export const DELIVERY_NAV_ITEMS = [
  { to: '/delivery', label: 'Dashboard & Active', icon: LayoutDashboard, end: true },
  { to: '/delivery/requests', label: 'Available Requests', icon: PackagePlus },
  { to: '/delivery/history', label: 'Delivery History', icon: History },
];

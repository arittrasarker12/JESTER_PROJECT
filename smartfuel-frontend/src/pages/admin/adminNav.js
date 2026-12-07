import { Activity, LayoutDashboard, Settings, ShieldCheck } from 'lucide-react';

export const ADMIN_NAV_ITEMS = [
  { to: '/admin', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/admin/verifications', label: 'Verifications', icon: ShieldCheck },
  { to: '/admin/settings', label: 'Prices & Settings', icon: Settings },
  { to: '/admin/monitoring', label: 'Orders & Deliveries', icon: Activity },
];

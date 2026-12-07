export const USER_ROLES = {
  CUSTOMER: 'customer',
  STATION_MANAGER: 'station_manager',
  DELIVERY_PARTNER: 'delivery_partner',
  ADMIN: 'admin',
};

export const ROLE_LABELS = {
  [USER_ROLES.CUSTOMER]: 'Customer',
  [USER_ROLES.STATION_MANAGER]: 'Station Manager',
  [USER_ROLES.DELIVERY_PARTNER]: 'Delivery Partner',
  [USER_ROLES.ADMIN]: 'Admin',
};

export const ROLE_HOME_PATHS = {
  [USER_ROLES.CUSTOMER]: '/customer',
  [USER_ROLES.STATION_MANAGER]: '/station',
  [USER_ROLES.DELIVERY_PARTNER]: '/delivery',
  [USER_ROLES.ADMIN]: '/admin',
};

export const FUEL_STATUS = {
  AVAILABLE: 'Available',
  LOW: 'Low',
  OUT: 'Out',
  UNKNOWN: 'Unknown',
};

export const FUEL_GRADES = ['Petrol 92', 'Octane 95', 'Diesel', 'CNG'];

export const ORDER_STATUS = {
  PENDING: 'Pending',
  ACCEPTED: 'Accepted',
  READY_FOR_PICKUP: 'Ready for Pickup',
  PICKED_UP: 'Picked Up',
  IN_TRANSIT: 'In Transit',
  DELIVERED: 'Delivered',
  CANCELLED: 'Cancelled',
  REJECTED: 'Rejected',
};

export const DELIVERY_PARTNER_STATUS = {
  AVAILABLE: 'Available',
  OFFLINE: 'Offline',
};

export const VERIFICATION_STATUS = {
  PENDING: 'Pending',
  VERIFIED: 'Verified',
  REJECTED: 'Rejected',
};

export const STALE_STOCK_HOURS = 6;

export const DEFAULT_MAP_CENTER = [23.8103, 90.4125];

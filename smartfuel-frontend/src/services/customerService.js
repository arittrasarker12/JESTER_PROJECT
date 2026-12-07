import apiClient from './apiClient';

export const customerService = {
  async getDashboardSummary() {
    const { data } = await apiClient.get('/customer/dashboard');
    return data;
  },

  async getVerifiedStations(params = {}) {
    const { data } = await apiClient.get('/stations', { params });
    return data;
  },

  async getOfficialPrices() {
    const { data } = await apiClient.get('/prices/official');
    return data;
  },

  async getStockSummary() {
    const { data } = await apiClient.get('/stock/summary');
    return data;
  },

  async getRecommendations(params = {}) {
    const { data } = await apiClient.get('/customer/recommendations', { params });
    return data;
  },

  async getVehicles() {
    const { data } = await apiClient.get('/customer/vehicles');
    return data;
  },

  async registerVehicle(payload) {
    const { data } = await apiClient.post('/customer/vehicles', payload);
    return data;
  },

  async getFillUpHistory(vehicleId) {
    const { data } = await apiClient.get('/customer/fillups', {
      params: vehicleId ? { vehicle_id: vehicleId } : {},
    });
    return data;
  },

  async recordFillUp(payload) {
    const { data } = await apiClient.post('/customer/fillups', payload);
    return data;
  },

  async getRefuelingReminders() {
    const { data } = await apiClient.get('/customer/reminders');
    return data;
  },

  async rateStation(stationId, payload) {
    const { data } = await apiClient.post(`/stations/${stationId}/ratings`, payload);
    return data;
  },

  async getStationRatings(stationId) {
    const { data } = await apiClient.get(`/stations/${stationId}/ratings`);
    return data;
  },

  async getOrders() {
    const { data } = await apiClient.get('/customer/orders');
    return data;
  },

  async placeDeliveryOrder(payload) {
    const { data } = await apiClient.post('/customer/orders', payload);
    return data;
  },

  async cancelOrder(orderId, reason = '') {
    const { data } = await apiClient.post(`/customer/orders/${orderId}/cancel`, {
      reason,
    });
    return data;
  },
};

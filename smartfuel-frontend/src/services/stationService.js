import apiClient from './apiClient';

export const stationService = {
  async getDashboard() {
    const { data } = await apiClient.get('/station/dashboard');
    return data;
  },

  async getInventory() {
    const { data } = await apiClient.get('/station/inventory');
    return data;
  },

  async updateInventory(grade, payload) {
    const { data } = await apiClient.put(`/station/inventory/${encodeURIComponent(grade)}`, payload);
    return data;
  },

  async getSales(params = {}) {
    const { data } = await apiClient.get('/station/sales', { params });
    return data;
  },

  async recordSale(payload) {
    const { data } = await apiClient.post('/station/sales', payload);
    return data;
  },

  async getIncomingOrders(params = {}) {
    const { data } = await apiClient.get('/station/orders', { params });
    return data;
  },

  async acceptOrder(orderId) {
    const { data } = await apiClient.post(`/station/orders/${orderId}/accept`);
    return data;
  },

  async rejectOrder(orderId, reason = '') {
    const { data } = await apiClient.post(`/station/orders/${orderId}/reject`, {
      reason,
    });
    return data;
  },

  async markOrderReady(orderId) {
    const { data } = await apiClient.post(`/station/orders/${orderId}/ready`);
    return data;
  },

  async getDemandForecasts() {
    const { data } = await apiClient.get('/station/forecasts');
    return data;
  },

  async getStockOutAlerts() {
    const { data } = await apiClient.get('/station/alerts');
    return data;
  },
};

import apiClient from './apiClient';

export const deliveryService = {
  async getDashboard() {
    const { data } = await apiClient.get('/delivery/dashboard');
    return data;
  },

  async updateAvailabilityStatus(status) {
    const { data } = await apiClient.patch('/delivery/status', { status });
    return data;
  },

  async getAvailableRequests() {
    const { data } = await apiClient.get('/delivery/requests');
    return data;
  },

  async acceptRequest(deliveryId) {
    const { data } = await apiClient.post(`/delivery/requests/${deliveryId}/accept`);
    return data;
  },

  async getActiveDeliveries() {
    const { data } = await apiClient.get('/delivery/active');
    return data;
  },

  async updateDeliveryStatus(deliveryId, status) {
    const { data } = await apiClient.patch(`/delivery/orders/${deliveryId}/status`, {
      status,
    });
    return data;
  },

  async getDeliveryHistory() {
    const { data } = await apiClient.get('/delivery/history');
    return data;
  },
};

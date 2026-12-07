import apiClient from './apiClient';

export const adminService = {
  async getDashboard() {
    const { data } = await apiClient.get('/admin/dashboard');
    return data;
  },

  async getStationRegistrations(status = '') {
    const { data } = await apiClient.get('/admin/stations', {
      params: status ? { status } : {},
    });
    return data;
  },

  async verifyStation(stationId) {
    const { data } = await apiClient.post(`/admin/stations/${stationId}/verify`);
    return data;
  },

  async rejectStation(stationId, reason = '') {
    const { data } = await apiClient.post(`/admin/stations/${stationId}/reject`, {
      reason,
    });
    return data;
  },

  async getDeliveryPartners(status = '') {
    const { data } = await apiClient.get('/admin/delivery-partners', {
      params: status ? { status } : {},
    });
    return data;
  },

  async verifyDeliveryPartner(partnerId) {
    const { data } = await apiClient.post(`/admin/delivery-partners/${partnerId}/verify`);
    return data;
  },

  async rejectDeliveryPartner(partnerId, reason = '') {
    const { data } = await apiClient.post(`/admin/delivery-partners/${partnerId}/reject`, {
      reason,
    });
    return data;
  },

  async getOfficialPrices() {
    const { data } = await apiClient.get('/admin/prices');
    return data;
  },

  async updateOfficialPrice(grade, pricePerLiter) {
    const { data } = await apiClient.put(`/admin/prices/${encodeURIComponent(grade)}`, {
      price_per_liter: Number(pricePerLiter),
    });
    return data;
  },

  async getSettings() {
    const { data } = await apiClient.get('/admin/settings');
    return data;
  },

  async updateSettings(payload) {
    const { data } = await apiClient.put('/admin/settings', payload);
    return data;
  },

  async getMonitoringData(params = {}) {
    const { data } = await apiClient.get('/admin/monitoring/orders', { params });
    return data;
  },
};

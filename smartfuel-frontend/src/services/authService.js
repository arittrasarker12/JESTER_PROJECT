import apiClient from './apiClient';

function getApiRootUrl() {
  const base = apiClient.defaults.baseURL || '';
  return base.replace(/\/v1\/?$/, '');
}

async function postWithV1Fallback(v1Path, legacyApiPath, payload) {
  try {
    const { data } = await apiClient.post(v1Path, payload);
    return data;
  } catch (err) {
    if (err?.response?.status === 404) {
      const rootUrl = getApiRootUrl();
      const { data } = await apiClient.post(legacyApiPath, payload, { baseURL: rootUrl });
      return data;
    }
    throw err;
  }
}

export const authService = {
  async login(credentials) {
    const { data } = await apiClient.post('/auth/login', credentials);
    return data;
  },

  async register(payload) {
    const { data } = await apiClient.post('/auth/register', payload);
    return data;
  },

  async getCurrentUser() {
    const { data } = await apiClient.get('/auth/me');
    return data;
  },

  async forgotPassword(payload) {
    return postWithV1Fallback('/auth/forgot-password', '/auth/forgot-password', payload);
  },

  async resetPassword(payload) {
    return postWithV1Fallback('/auth/reset-password', '/auth/reset-password', payload);
  },
};

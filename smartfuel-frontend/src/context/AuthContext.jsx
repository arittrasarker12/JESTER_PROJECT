import { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { authService } from '../services/authService';
import { TOKEN_STORAGE_KEY, USER_STORAGE_KEY } from '../services/apiClient';
import { ROLE_HOME_PATHS } from '../utils/constants';

const AuthContext = createContext(null);

function readStoredUser() {
  try {
    const raw = localStorage.getItem(USER_STORAGE_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function AuthProvider({ children }) {
  const [token, setToken] = useState(() => localStorage.getItem(TOKEN_STORAGE_KEY));
  const [user, setUser] = useState(() => readStoredUser());
  const [initializing, setInitializing] = useState(Boolean(localStorage.getItem(TOKEN_STORAGE_KEY)));

  const persistSession = useCallback((accessToken, userData) => {
    localStorage.setItem(TOKEN_STORAGE_KEY, accessToken);
    localStorage.setItem(USER_STORAGE_KEY, JSON.stringify(userData));
    setToken(accessToken);
    setUser(userData);
  }, []);

  const logout = useCallback(() => {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    localStorage.removeItem(USER_STORAGE_KEY);
    setToken(null);
    setUser(null);
  }, []);

  useEffect(() => {
    const handleUnauthorized = () => {
      logout();
    };
    window.addEventListener('smartfuel:unauthorized', handleUnauthorized);
    return () => window.removeEventListener('smartfuel:unauthorized', handleUnauthorized);
  }, [logout]);

  useEffect(() => {
    let active = true;
    async function hydrateUser() {
      if (!token) {
        if (active) setInitializing(false);
        return;
      }
      try {
        const currentUser = await authService.getCurrentUser();
        if (active && currentUser) {
          localStorage.setItem(USER_STORAGE_KEY, JSON.stringify(currentUser));
          setUser(currentUser);
        }
      } catch {
        // Keep session cleared if token verification fails via 401 interceptor
      } finally {
        if (active) setInitializing(false);
      }
    }
    hydrateUser();
    return () => {
      active = false;
    };
  }, [token]);

  const login = useCallback(
    async (credentials) => {
      const response = await authService.login(credentials);
      const accessToken = response.access_token || response.token;
      const userData = response.user;
      if (!accessToken || !userData) {
        throw new Error('Invalid authentication response from server.');
      }
      persistSession(accessToken, userData);
      return userData;
    },
    [persistSession]
  );

  const register = useCallback(
    async (payload) => {
      const response = await authService.register(payload);
      const accessToken = response.access_token || response.token;
      const userData = response.user;
      if (accessToken && userData) {
        persistSession(accessToken, userData);
      }
      return response;
    },
    [persistSession]
  );

  const getHomePath = useCallback((role) => {
    return ROLE_HOME_PATHS[role] || '/login';
  }, []);

  return (
    <AuthContext.Provider
      value={{
        token,
        user,
        isAuthenticated: Boolean(token && user),
        initializing,
        login,
        register,
        logout,
        getHomePath,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used inside AuthProvider');
  }
  return ctx;
}

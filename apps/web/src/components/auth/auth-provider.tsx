"use client";

import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

import {
  API_BASE_URL,
  apiFetch as requestApi,
} from "@/lib/api-client";

export type AuthenticatedUser = {
  id: string;
  email: string;
  full_name: string | null;
  is_active: boolean;
};

type AuthState = {
  accessToken: string | null;
  expiresAt: number;
  user: AuthenticatedUser | null;
};

type AuthContextValue = {
  accessToken: string | null;
  user: AuthenticatedUser | null;
  isAuthenticated: boolean;
  restoreSession: (force?: boolean) => Promise<boolean>;
  logout: () => Promise<void>;
  apiFetch: (path: string, init?: RequestInit) => Promise<Response>;
};

type RefreshResponse = {
  access_token: string;
  expires_in: number;
};

const EMPTY_AUTH_STATE: AuthState = {
  accessToken: null,
  expiresAt: 0,
  user: null,
};

const AuthContext = createContext<AuthContextValue | null>(null);

function isRefreshResponse(value: unknown): value is RefreshResponse {
  return (
    typeof value === "object" &&
    value !== null &&
    "access_token" in value &&
    typeof value.access_token === "string" &&
    "expires_in" in value &&
    typeof value.expires_in === "number" &&
    Number.isFinite(value.expires_in) &&
    value.expires_in > 0
  );
}

function isAuthenticatedUser(value: unknown): value is AuthenticatedUser {
  return (
    typeof value === "object" &&
    value !== null &&
    "id" in value &&
    typeof value.id === "string" &&
    "email" in value &&
    typeof value.email === "string" &&
    "full_name" in value &&
    (typeof value.full_name === "string" || value.full_name === null) &&
    "is_active" in value &&
    typeof value.is_active === "boolean"
  );
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [authState, setAuthState] = useState<AuthState>(EMPTY_AUTH_STATE);
  const authStateRef = useRef<AuthState>(EMPTY_AUTH_STATE);
  const refreshRequestRef = useRef<Promise<boolean> | null>(null);
  const authVersionRef = useRef(0);

  const updateAuthState = useCallback((state: AuthState) => {
    authStateRef.current = state;
    setAuthState(state);
  }, []);

  const clearSession = useCallback(() => {
    authVersionRef.current += 1;
    updateAuthState(EMPTY_AUTH_STATE);
  }, [updateAuthState]);

  const restoreSession = useCallback(
    async (force = false): Promise<boolean> => {
      const currentState = authStateRef.current;

      if (
        !force &&
        currentState.accessToken &&
        currentState.user &&
        currentState.expiresAt > Date.now() + 30_000
      ) {
        return true;
      }

      if (refreshRequestRef.current) {
        return refreshRequestRef.current;
      }

      const authVersion = authVersionRef.current;
      const refreshRequest = (async () => {
        const clearIfCurrent = () => {
          if (authVersionRef.current === authVersion) {
            updateAuthState(EMPTY_AUTH_STATE);
          }
        };

        try {
          const response = await fetch(`${API_BASE_URL}/auth/refresh`, {
            method: "POST",
            credentials: "include",
          });

          if (!response.ok) {
            clearIfCurrent();
            return false;
          }

          const refreshData: unknown = await response.json();

          if (!isRefreshResponse(refreshData)) {
            clearIfCurrent();
            return false;
          }

          const userResponse = await fetch(`${API_BASE_URL}/auth/me`, {
            credentials: "include",
            headers: {
              Authorization: `Bearer ${refreshData.access_token}`,
            },
          });

          if (!userResponse.ok) {
            clearIfCurrent();
            return false;
          }

          const userData: unknown = await userResponse.json();

          if (!isAuthenticatedUser(userData)) {
            clearIfCurrent();
            return false;
          }

          if (authVersionRef.current !== authVersion) {
            return false;
          }

          updateAuthState({
            accessToken: refreshData.access_token,
            expiresAt: Date.now() + refreshData.expires_in * 1000,
            user: userData,
          });

          return true;
        } catch {
          clearIfCurrent();
          return false;
        }
      })();

      refreshRequestRef.current = refreshRequest;

      try {
        return await refreshRequest;
      } finally {
        if (refreshRequestRef.current === refreshRequest) {
          refreshRequestRef.current = null;
        }
      }
    },
    [updateAuthState],
  );

  const logout = useCallback(async () => {
    const pendingRefresh = refreshRequestRef.current;
    authVersionRef.current += 1;

    if (pendingRefresh) {
      await pendingRefresh;
    }

    const response = await fetch(`${API_BASE_URL}/auth/logout`, {
      method: "POST",
      credentials: "include",
    });

    if (!response.ok) {
      throw new Error("Unable to complete logout.");
    }

    updateAuthState(EMPTY_AUTH_STATE);
  }, [updateAuthState]);

  const apiFetch = useCallback(
    (path: string, init: RequestInit = {}) =>
      requestApi(path, init, {
        getAccessToken: () => authStateRef.current.accessToken,
        isAccessTokenExpiring: () => {
          const currentState = authStateRef.current;

          return Boolean(
            currentState.accessToken &&
              currentState.expiresAt <= Date.now() + 30_000,
          );
        },
        refreshSession: () => restoreSession(true),
        clearSession,
      }),
    [clearSession, restoreSession],
  );

  const contextValue = useMemo<AuthContextValue>(
    () => ({
      accessToken: authState.accessToken,
      user: authState.user,
      isAuthenticated: Boolean(authState.accessToken && authState.user),
      restoreSession,
      logout,
      apiFetch,
    }),
    [apiFetch, authState, logout, restoreSession],
  );

  return (
    <AuthContext.Provider value={contextValue}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);

  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider.");
  }

  return context;
}

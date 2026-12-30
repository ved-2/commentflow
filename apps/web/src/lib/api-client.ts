export const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1"
).replace(/\/+$/, "");

export type ApiAuthCallbacks = {
  getAccessToken: () => string | null;
  isAccessTokenExpiring: () => boolean;
  refreshSession: () => Promise<boolean>;
  clearSession: () => void;
};

export async function apiFetch(
  path: string,
  init: RequestInit = {},
  auth: ApiAuthCallbacks,
): Promise<Response> {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const url = `${API_BASE_URL}${normalizedPath}`;
  const pathname = new URL(url).pathname;
  const isSessionEndpoint =
    pathname.endsWith("/auth/refresh") ||
    pathname.endsWith("/auth/logout");

  let refreshAttempted = false;

  const sendRequest = () => {
    const headers = new Headers(init.headers);
    const accessToken = auth.getAccessToken();

    if (accessToken) {
      headers.set("Authorization", `Bearer ${accessToken}`);
    } else {
      headers.delete("Authorization");
    }

    return fetch(url, {
      ...init,
      headers,
      credentials: "include",
    });
  };

  if (!isSessionEndpoint && auth.isAccessTokenExpiring()) {
    refreshAttempted = true;

    if (!(await auth.refreshSession())) {
      auth.clearSession();
    }
  }

  let response = await sendRequest();

  if (
    response.status === 401 &&
    !isSessionEndpoint &&
    !refreshAttempted
  ) {
    refreshAttempted = true;

    if (await auth.refreshSession()) {
      response = await sendRequest();
    } else {
      auth.clearSession();
    }
  }

  if (response.status === 401 && !isSessionEndpoint) {
    auth.clearSession();
  }

  return response;
}

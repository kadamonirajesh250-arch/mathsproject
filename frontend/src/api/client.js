const API_BASE = "";
const TOKEN_KEY = "study_buddy_token";
const USER_KEY = "study_buddy_user";

export function getStoredToken() {
  return localStorage.getItem(TOKEN_KEY) || "";
}

export function setStoredToken(token) {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
    localStorage.removeItem("study_buddy_active_notebook");
  }
}

export function getStoredUser() {
  try {
    const raw = localStorage.getItem(USER_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function setStoredUser(user) {
  if (user) {
    try {
      localStorage.setItem(USER_KEY, JSON.stringify(user));
    } catch {
      // Ignore storage quota errors
    }
  } else {
    localStorage.removeItem(USER_KEY);
  }
}

function extractErrorMessage(data, fallback) {
  const detail = data?.detail ?? data?.message;
  if (typeof detail === "string" && detail.trim()) {
    return detail;
  }
  if (Array.isArray(detail) && detail.length > 0) {
    return detail
      .map((item) => (typeof item === "string" ? item : item?.msg || JSON.stringify(item)))
      .join("; ");
  }
  return fallback;
}

export async function apiRequest(path, options = {}) {
  const token = getStoredToken();
  const headers = { ...(options.headers || {}) };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  if (!(options.body instanceof FormData) && !headers["Content-Type"] && options.method && options.method !== "GET") {
    headers["Content-Type"] = "application/json";
  }

  let res;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers,
    });
  } catch {
    throw new Error("Unable to reach the Study Buddy server. Please check that it is running.");
  }

  if (res.status === 401) {
    // Allow auth screen to handle invalid/expired token
    const data = await res.json().catch(() => ({}));
    const msg = extractErrorMessage(data, "Authentication required");
    const isAuthAttempt =
      path === "/api/auth/login" ||
      path === "/api/auth/register" ||
      Boolean(options.skipUnauthorizedEvent);
    if (!isAuthAttempt) {
      setStoredToken("");
      if (typeof window !== "undefined") {
        window.dispatchEvent(new CustomEvent("studybuddy:unauthorized", { detail: msg }));
      }
    }
    const err = new Error(msg);
    err.status = 401;
    throw err;
  }

  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(data, `Request failed (${res.status})`));
  }

  return res.json();
}

export function getDownloadUrl(path) {
  const token = getStoredToken();
  const sep = path.includes("?") ? "&" : "?";
  return `${API_BASE}${path}${token ? `${sep}token=${encodeURIComponent(token)}` : ""}`;
}

const API_BASE = "";
const TOKEN_KEY = "study_buddy_token";
const USER_KEY = "study_buddy_user";
const ACTIVE_NB_KEY = "study_buddy_active_notebook";
const DOCS_CACHE_KEY = "study_buddy_docs_cache";

const docIdMap = new Map();

export function getStoredToken() {
  return localStorage.getItem(TOKEN_KEY) || "";
}

export function setStoredToken(token) {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
    localStorage.removeItem(ACTIVE_NB_KEY);
    localStorage.removeItem(DOCS_CACHE_KEY);
    docIdMap.clear();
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
      const prev = getStoredUser();
      if (prev?.username && user.username && prev.username !== user.username) {
        localStorage.removeItem(DOCS_CACHE_KEY);
        localStorage.removeItem(ACTIVE_NB_KEY);
        docIdMap.clear();
      }
      localStorage.setItem(USER_KEY, JSON.stringify(user));
    } catch {
      // Ignore storage quota errors
    }
  } else {
    localStorage.removeItem(USER_KEY);
  }
}

function getCachedDocs() {
  try {
    const user = getStoredUser();
    const raw = localStorage.getItem(DOCS_CACHE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (user?.username && parsed?.username && parsed.username !== user.username) {
      return [];
    }
    return Array.isArray(parsed?.docs) ? parsed.docs : [];
  } catch {
    return [];
  }
}

function saveCachedDocs(docs) {
  try {
    const user = getStoredUser();
    const trimmed = docs.slice(0, 25).map((d) => ({
      ...d,
      extracted_text: typeof d.extracted_text === "string" ? d.extracted_text.slice(0, 120000) : "",
    }));
    localStorage.setItem(
      DOCS_CACHE_KEY,
      JSON.stringify({ username: user?.username || "", docs: trimmed })
    );
  } catch {
    // Ignore storage quota errors
  }
}

function upsertCachedDoc(doc) {
  if (!doc || !doc.title || !doc.extracted_text) return;
  const list = getCachedDocs();
  const keyTitle = doc.title.trim().toLowerCase();
  const keyType = (doc.file_type || "pdf").toLowerCase();
  const entry = {
    local_id: doc.id,
    id: doc.id,
    title: doc.title,
    subject_name: doc.subject_name || "General",
    module_name: doc.module_name || doc.subject_name || "General",
    file_type: keyType,
    filename: doc.filename || null,
    extracted_text: doc.extracted_text,
    chapters: doc.chapters || [],
    topics: doc.topics || [],
    page_count: doc.page_count || 1,
    word_count: doc.word_count || 0,
  };
  const filtered = list.filter(
    (d) =>
      d.id !== doc.id &&
      !((d.title || "").trim().toLowerCase() === keyTitle && (d.file_type || "pdf").toLowerCase() === keyType)
  );
  saveCachedDocs([entry, ...filtered]);
}

function removeCachedDocById(docId) {
  const numId = Number(docId);
  const mappedId = docIdMap.get(numId);
  const list = getCachedDocs().filter(
    (d) => Number(d.id) !== numId && Number(d.local_id) !== numId && (mappedId == null || Number(d.id) !== Number(mappedId))
  );
  saveCachedDocs(list);
}

async function syncCachedDocsToServer() {
  const cached = getCachedDocs();
  if (!cached.length) return null;
  const syncRes = await apiRequest("/api/notes/sync", {
    method: "POST",
    body: JSON.stringify({ documents: cached }),
    skipDocSync: true,
  });
  const idMap = syncRes?.id_map || {};
  Object.entries(idMap).forEach(([oldId, newId]) => {
    docIdMap.set(Number(oldId), Number(newId));
  });
  if (Object.keys(idMap).length > 0) {
    const updated = cached.map((d) => {
      const nextId = idMap[String(d.local_id)] ?? idMap[String(d.id)];
      return nextId ? { ...d, id: nextId, local_id: nextId } : d;
    });
    saveCachedDocs(updated);
  }
  return syncRes;
}

function remapDocumentIdsInBody(rawBody) {
  if (typeof rawBody !== "string") return rawBody;
  try {
    const parsed = JSON.parse(rawBody);
    let changed = false;
    if (parsed.document_id != null && docIdMap.has(Number(parsed.document_id))) {
      parsed.document_id = docIdMap.get(Number(parsed.document_id));
      changed = true;
    }
    if (Array.isArray(parsed.document_ids)) {
      parsed.document_ids = parsed.document_ids.map((id) => {
        const mapped = docIdMap.get(Number(id));
        if (mapped != null) changed = true;
        return mapped != null ? mapped : id;
      });
    }
    return changed ? JSON.stringify(parsed) : rawBody;
  } catch {
    return rawBody;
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

  const cached = getCachedDocs();
  const isDocConsumerEndpoint =
    path.startsWith("/api/quiz/generate") ||
    path.startsWith("/api/flashcards/generate") ||
    path.startsWith("/api/notes/summarize") ||
    path.startsWith("/api/notebooks/generate") ||
    path.startsWith("/api/notes/documents/");

  if ((res.status === 404 || res.status === 400) && !options.skipDocSync && isDocConsumerEndpoint && cached.length > 0) {
    try {
      await syncCachedDocsToServer();
      const remappedBody = remapDocumentIdsInBody(options.body);
      let retryPath = path;
      const docMatch = path.match(/^\/api\/notes\/documents\/(\d+)(\/.*)?$/);
      if (docMatch && docIdMap.has(Number(docMatch[1]))) {
        retryPath = `/api/notes/documents/${docIdMap.get(Number(docMatch[1]))}${docMatch[2] || ""}`;
      }
      return await apiRequest(retryPath, { ...options, body: remappedBody, skipDocSync: true });
    } catch {
      // Fall through to normal error handling
    }
  }

  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(data, `Request failed (${res.status})`));
  }

  const jsonData = await res.json();

  // Keep local browser backup of uploaded/created documents for ephemeral serverless containers
  if (!options.skipDocSync) {
    if (
      (path === "/api/notes/upload" ||
        path === "/api/notes/paste" ||
        path === "/api/notes/agent-create" ||
        path === "/api/notes/generate-topics-pdf" ||
        /^\/api\/notes\/documents\/\d+(\/replace)?$/.test(path)) &&
      jsonData?.document?.extracted_text
    ) {
      upsertCachedDoc(jsonData.document);
    } else if (options.method === "DELETE") {
      const delMatch = path.match(/^\/api\/notes\/documents\/(\d+)$/);
      if (delMatch) removeCachedDocById(delMatch[1]);
    } else if (
      cached.length > 0 &&
      (path === "/api/notes/documents" || path === "/api/notes/documents?" || path === "/api/notes/syllabus" || path === "/api/analytics/dashboard")
    ) {
      const serverDocs = jsonData?.documents;
      let needsSync = false;
      if (Array.isArray(serverDocs)) {
        const presentKeys = new Set(
          serverDocs.map((d) => `${(d.title || "").trim().toLowerCase()}::${(d.file_type || "pdf").toLowerCase()}`)
        );
        needsSync = cached.some(
          (c) => !presentKeys.has(`${(c.title || "").trim().toLowerCase()}::${(c.file_type || "pdf").toLowerCase()}`)
        );
      } else if (jsonData?.kpis && (jsonData.kpis.total_documents ?? 0) < cached.length) {
        needsSync = true;
      }
      if (needsSync) {
        try {
          await syncCachedDocsToServer();
          return await apiRequest(path, { ...options, skipDocSync: true });
        } catch {
          // Ignore sync failure and return initial response
        }
      }
    }
  }

  return jsonData;
}

export function getDownloadUrl(path) {
  const token = getStoredToken();
  const sep = path.includes("?") ? "&" : "?";
  return `${API_BASE}${path}${token ? `${sep}token=${encodeURIComponent(token)}` : ""}`;
}

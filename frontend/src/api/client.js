const API_BASE = "";
const TOKEN_KEY = "study_buddy_token";
const USER_KEY = "study_buddy_user";
const ACTIVE_NB_KEY = "study_buddy_active_notebook";
const DOCS_CACHE_KEY = "study_buddy_docs_cache";

const docIdMap = new Map();
let syncInFlightPromise = null;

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
      if (
        prev?.username &&
        user.username &&
        prev.username.toLowerCase() !== user.username.toLowerCase()
      ) {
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
    if (
      user?.username &&
      parsed?.username &&
      parsed.username.toLowerCase() !== user.username.toLowerCase()
    ) {
      return [];
    }
    return Array.isArray(parsed?.docs) ? parsed.docs : [];
  } catch {
    return [];
  }
}

function saveCachedDocs(docs) {
  const user = getStoredUser();
  const username = user?.username || "";
  const attempts = [
    { maxDocs: 25, maxChars: 100000 },
    { maxDocs: 15, maxChars: 40000 },
    { maxDocs: 8, maxChars: 12000 },
    { maxDocs: 4, maxChars: 4000 },
  ];
  for (const { maxDocs, maxChars } of attempts) {
    try {
      const trimmed = docs.slice(0, maxDocs).map((d) => ({
        ...d,
        extracted_text:
          typeof d.extracted_text === "string"
            ? d.extracted_text.slice(0, maxChars)
            : "",
      }));
      localStorage.setItem(
        DOCS_CACHE_KEY,
        JSON.stringify({ username, docs: trimmed })
      );
      return;
    } catch {
      // Retry with smaller payload if browser storage quota is tight
    }
  }
}

function docKey(d) {
  return `${(d?.title || "").trim().toLowerCase()}::${(d?.file_type || "pdf").trim().toLowerCase()}`;
}

function toDocSummary(d) {
  const text = typeof d.extracted_text === "string" ? d.extracted_text : "";
  return {
    id: d.id,
    subject_id: d.subject_id || 1,
    subject_name: d.subject_name || "General",
    module_name: d.module_name || d.subject_name || "General",
    title: d.title,
    filename: d.filename || null,
    file_type: (d.file_type || "pdf").toLowerCase(),
    word_count: d.word_count || (text ? text.split(/\s+/).filter(Boolean).length : 0),
    page_count: d.page_count || 1,
    chapters: Array.isArray(d.chapters) ? d.chapters : [],
    topics: Array.isArray(d.topics) ? d.topics : [],
    preview:
      d.preview ||
      (text.length > 280 ? `${text.slice(0, 280)}...` : text),
    created_at: d.created_at || new Date().toISOString(),
  };
}

function upsertCachedDoc(doc) {
  if (!doc || !doc.title || !doc.extracted_text) return;
  const list = getCachedDocs();
  const key = docKey(doc);
  const entry = {
    local_id: doc.id,
    id: doc.id,
    subject_id: doc.subject_id || 1,
    title: doc.title,
    subject_name: doc.subject_name || "General",
    module_name: doc.module_name || doc.subject_name || "General",
    file_type: (doc.file_type || "pdf").toLowerCase(),
    filename: doc.filename || null,
    extracted_text: doc.extracted_text,
    preview:
      doc.preview ||
      (doc.extracted_text.length > 280
        ? `${doc.extracted_text.slice(0, 280)}...`
        : doc.extracted_text),
    chapters: doc.chapters || [],
    topics: doc.topics || [],
    page_count: doc.page_count || 1,
    word_count: doc.word_count || 0,
    created_at: doc.created_at || new Date().toISOString(),
  };
  const filtered = list.filter(
    (d) => Number(d.id) !== Number(doc.id) && docKey(d) !== key
  );
  saveCachedDocs([entry, ...filtered]);
}

function removeCachedDocById(docId) {
  const numId = Number(docId);
  const mappedId = docIdMap.get(numId);
  const list = getCachedDocs().filter(
    (d) =>
      Number(d.id) !== numId &&
      Number(d.local_id) !== numId &&
      (mappedId == null || Number(d.id) !== Number(mappedId))
  );
  saveCachedDocs(list);
}

function mergeServerAndCachedDocs(serverDocs, cachedDocs, filterSubjectId = null) {
  const merged = [];
  const seen = new Set();

  for (const sDoc of serverDocs || []) {
    const k = docKey(sDoc);
    if (!seen.has(k)) {
      seen.add(k);
      merged.push(sDoc);
    }
  }

  for (const cDoc of cachedDocs || []) {
    const k = docKey(cDoc);
    if (seen.has(k)) continue;
    if (
      filterSubjectId &&
      Number(cDoc.subject_id) !== Number(filterSubjectId)
    ) {
      continue;
    }
    seen.add(k);
    merged.push(toDocSummary(cDoc));
  }

  return merged;
}

function findCachedDocById(docId) {
  const numId = Number(docId);
  const mapped = docIdMap.get(numId);
  return getCachedDocs().find(
    (d) =>
      Number(d.id) === numId ||
      Number(d.local_id) === numId ||
      (mapped != null && Number(d.id) === Number(mapped))
  );
}

async function syncCachedDocsToServer() {
  const cached = getCachedDocs();
  if (!cached.length) return null;

  if (syncInFlightPromise) {
    return syncInFlightPromise;
  }

  syncInFlightPromise = (async () => {
    try {
      const syncRes = await apiRequest("/api/notes/sync", {
        method: "POST",
        body: JSON.stringify({
          documents: cached.map((d) => ({
            local_id: Number(d.local_id ?? d.id) || null,
            title: d.title,
            subject_name: d.subject_name || "General",
            module_name: d.module_name || d.subject_name || "General",
            file_type: d.file_type || "pdf",
            filename: d.filename || null,
            extracted_text: d.extracted_text || "",
            chapters: Array.isArray(d.chapters) ? d.chapters : [],
            topics: Array.isArray(d.topics) ? d.topics : [],
            page_count: Number(d.page_count) || 1,
            word_count: Number(d.word_count) || 0,
          })),
        }),
        skipDocSync: true,
      });
      const idMap = syncRes?.id_map || {};
      const byKey = new Map(
        (syncRes?.documents || []).map((sd) => [docKey(sd), sd])
      );
      Object.entries(idMap).forEach(([oldId, newId]) => {
        docIdMap.set(Number(oldId), Number(newId));
      });
      const updated = cached.map((d) => {
        const matched = byKey.get(docKey(d));
        const nextId =
          idMap[String(d.local_id)] ?? idMap[String(d.id)] ?? matched?.id;
        if (nextId && Number(d.id) !== Number(nextId)) {
          docIdMap.set(Number(d.id), Number(nextId));
        }
        return nextId
          ? {
              ...d,
              id: Number(nextId),
              local_id: Number(nextId),
              subject_id: matched?.subject_id || d.subject_id,
            }
          : d;
      });
      saveCachedDocs(updated);
      return syncRes;
    } finally {
      syncInFlightPromise = null;
    }
  })();

  return syncInFlightPromise;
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
      .map((item) =>
        typeof item === "string" ? item : item?.msg || JSON.stringify(item)
      )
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
  if (
    !(options.body instanceof FormData) &&
    !headers["Content-Type"] &&
    options.method &&
    options.method !== "GET"
  ) {
    headers["Content-Type"] = "application/json";
  }

  let res;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers,
    });
  } catch {
    throw new Error(
      "Unable to reach the Study Buddy server. Please check that it is running."
    );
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
        window.dispatchEvent(
          new CustomEvent("studybuddy:unauthorized", { detail: msg })
        );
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
    path.startsWith("/api/chat/ask") ||
    path.startsWith("/api/chat/teach/start") ||
    path.startsWith("/api/notes/documents/");

  if (
    (res.status === 404 || res.status === 400) &&
    !options.skipDocSync &&
    isDocConsumerEndpoint &&
    cached.length > 0
  ) {
    const docMatch = path.match(/^\/api\/notes\/documents\/(\d+)(\/.*)?$/);
    if (
      docMatch &&
      (!options.method || options.method === "GET") &&
      !docMatch[2]
    ) {
      try {
        await syncCachedDocsToServer();
      } catch {
        // Ignore sync failure and serve cached fallback
      }
      const fallbackDoc = findCachedDocById(docMatch[1]);
      if (fallbackDoc) {
        return { document: { ...toDocSummary(fallbackDoc), extracted_text: fallbackDoc.extracted_text } };
      }
    }

    try {
      await syncCachedDocsToServer();
      const remappedBody = remapDocumentIdsInBody(options.body);
      let retryPath = path;
      if (docMatch && docIdMap.has(Number(docMatch[1]))) {
        retryPath = `/api/notes/documents/${docIdMap.get(Number(docMatch[1]))}${docMatch[2] || ""}`;
      }
      return await apiRequest(retryPath, {
        ...options,
        body: remappedBody,
        skipDocSync: true,
      });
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
    } else if (cached.length > 0) {
      const [basePath, queryStr = ""] = path.split("?");
      const queryParams = new URLSearchParams(queryStr);
      const hasSearchFilter = Boolean((queryParams.get("q") || "").trim());
      const filterSubjId = queryParams.get("subject_id") || null;

      const isDocsListPath = basePath === "/api/notes/documents" && !hasSearchFilter;
      const isSyllabusPath = basePath === "/api/notes/syllabus";
      const isDashboardPath = basePath === "/api/analytics/dashboard";

      if (isDocsListPath || isSyllabusPath || isDashboardPath) {
        const serverDocs = Array.isArray(jsonData?.documents) ? jsonData.documents : [];
        const presentKeys = new Set(serverDocs.map((d) => docKey(d)));
        const missingFromServer = isDashboardPath
          ? (jsonData?.kpis?.total_documents ?? 0) < cached.length
          : cached.some((c) => !presentKeys.has(docKey(c)));

        let syncedDocs = serverDocs;
        if (missingFromServer) {
          try {
            const syncRes = await syncCachedDocsToServer();
            if (Array.isArray(syncRes?.documents) && syncRes.documents.length >= serverDocs.length) {
              syncedDocs = syncRes.documents;
            }
          } catch {
            // Fall back to client-side merge below
          }
        }

        const latestCached = getCachedDocs();
        if (isDocsListPath || isSyllabusPath) {
          const filteredSyncedDocs = filterSubjId
            ? syncedDocs.filter((d) => Number(d.subject_id) === Number(filterSubjId))
            : syncedDocs;
          const mergedDocs = mergeServerAndCachedDocs(
            filteredSyncedDocs,
            latestCached,
            filterSubjId
          );
          jsonData.documents = mergedDocs;

          if (isSyllabusPath) {
            const existingTopics = Array.isArray(jsonData.topics) ? jsonData.topics : [];
            const topicKeys = new Set(
              existingTopics.map((t) => (t.name || "").trim().toLowerCase())
            );
            const mergedTopics = [...existingTopics];
            for (const d of mergedDocs) {
              for (const tName of d.topics || []) {
                const clean = (tName || "").trim();
                if (clean && !topicKeys.has(clean.toLowerCase())) {
                  topicKeys.add(clean.toLowerCase());
                  mergedTopics.push({
                    id: mergedTopics.length + 1000,
                    subject_id: d.subject_id || 1,
                    subject_name: d.subject_name || "General",
                    module_name: d.module_name || "General",
                    name: clean,
                    accuracy: 0,
                    revision_status: "Not Started",
                    is_core_syllabus: false,
                  });
                }
              }
            }
            jsonData.topics = mergedTopics;
          }
        } else if (isDashboardPath && jsonData?.kpis) {
          const mergedCount = Math.max(
            jsonData.kpis.total_documents ?? 0,
            latestCached.length
          );
          jsonData.kpis.total_documents = mergedCount;
        }
      }
    }
  }

  return jsonData;
}

export async function fetchDocumentBlobUrl(docId) {
  const token = getStoredToken();
  const headers = token ? { Authorization: `Bearer ${token}` } : {};
  let res = await fetch(`${API_BASE}/api/notes/documents/${docId}/file`, { headers });
  if (res.status === 404 && getCachedDocs().length > 0) {
    try {
      await syncCachedDocsToServer();
      const nextId = docIdMap.get(Number(docId)) || docId;
      res = await fetch(`${API_BASE}/api/notes/documents/${nextId}/file`, { headers });
    } catch {
      // Ignore
    }
  }
  if (!res.ok) {
    throw new Error("Unable to load PDF preview.");
  }
  const blob = await res.blob();
  return URL.createObjectURL(blob);
}

export function getDownloadUrl(path) {
  const token = getStoredToken();
  const sep = path.includes("?") ? "&" : "?";
  return `${API_BASE}${path}${token ? `${sep}token=${encodeURIComponent(token)}` : ""}`;
}

// Frontend API client (works directly when served by FastAPI or standalone via Python http.server)
window.VoxAPI = (function () {
  const API_BASE =
    window.location.port === "8000" || window.location.protocol === "https:"
      ? ""
      : "http://127.0.0.1:8000";

  const TOKEN_KEY = "voxintel_token";

  function getToken() {
    return localStorage.getItem(TOKEN_KEY) || sessionStorage.getItem(TOKEN_KEY);
  }

  function setToken(token, rememberMe = true) {
    clearToken();
    (rememberMe ? localStorage : sessionStorage).setItem(TOKEN_KEY, token);
  }

  function clearToken() {
    localStorage.removeItem(TOKEN_KEY);
    sessionStorage.removeItem(TOKEN_KEY);
  }

  async function request(path, options = {}) {
    const token = getToken();
    const headers = Object.assign({}, options.headers || {});
    if (token) headers.Authorization = `Bearer ${token}`;
    if (options.body && !(options.body instanceof FormData) && !headers["Content-Type"]) {
      headers["Content-Type"] = "application/json";
    }

    let response;
    try {
      response = await fetch(`${API_BASE}${path}`, Object.assign({}, options, { headers }));
    } catch {
      throw new Error("Unable to reach the server. Please make sure the FastAPI backend is running.");
    }

    const data = await response.json().catch(() => null);
    if (response.status === 401) {
      clearToken();
      window.dispatchEvent(new CustomEvent("auth:expired"));
    }
    if (!response.ok) {
      const detail = data && data.detail;
      const msg = Array.isArray(detail)
        ? detail.map((d) => d.msg).join(", ")
        : detail || `Request failed (${response.status})`;
      throw new Error(msg);
    }
    return data;
  }

  function uploadVideo(file, language, onProgress) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", `${API_BASE}/api/videos/upload`);
      const token = getToken();
      if (token) xhr.setRequestHeader("Authorization", `Bearer ${token}`);

      xhr.upload.onprogress = (e) => {
        if (e.lengthComputable && onProgress) {
          onProgress(Math.round((e.loaded / e.total) * 100));
        }
      };

      xhr.onload = () => {
        let data = null;
        try { data = JSON.parse(xhr.responseText); } catch {}
        if (xhr.status === 401) {
          clearToken();
          window.dispatchEvent(new CustomEvent("auth:expired"));
        }
        if (xhr.status >= 200 && xhr.status < 300) resolve(data);
        else reject(new Error((data && data.detail) || `Upload failed (${xhr.status})`));
      };

      xhr.onerror = () => reject(new Error("Network error during upload."));

      const formData = new FormData();
      formData.append("file", file);
      formData.append("language", language);
      xhr.send(formData);
    });
  }

  return {
    getToken,
    setToken,
    clearToken,
    sendOtp: (payload) => request("/api/auth/send-otp", { method: "POST", body: JSON.stringify(payload) }),
    register: (payload) => request("/api/auth/register", { method: "POST", body: JSON.stringify(payload) }),
    login: (payload) => request("/api/auth/login", { method: "POST", body: JSON.stringify(payload) }),
    forgotPassword: (email) => request("/api/auth/forgot-password", { method: "POST", body: JSON.stringify({ email }) }),
    resetPassword: (token, new_password) =>
      request("/api/auth/reset-password", { method: "POST", body: JSON.stringify({ token, new_password }) }),
    logout: () => request("/api/auth/logout", { method: "POST" }),
    me: () => request("/api/auth/me"),
    getLanguages: () => request("/api/videos/languages"),
    submitYouTube: (url, language) =>
      request("/api/videos/youtube", { method: "POST", body: JSON.stringify({ url, language }) }),
    uploadVideo,
    listVideos: () => request("/api/videos"),
    getVideo: (id) => request(`/api/videos/${id}`),
    getVideoStatus: (id) => request(`/api/videos/${id}/status`),
    getVideoTranscript: (id) => request(`/api/videos/${id}/transcript`),
    getVideoTranscriptEnglish: (id) => request(`/api/videos/${id}/transcript/english`),
    retryVideo: (id) => request(`/api/videos/${id}/process`, { method: "POST" }),
    deleteVideo: (id) => request(`/api/videos/${id}`, { method: "DELETE" }),
    askQuestion: (videoId, question) =>
      request(`/api/chat/${videoId}`, { method: "POST", body: JSON.stringify({ question }) }),
    getVideoChatHistory: (videoId) => request(`/api/chat/${videoId}/history`),
    clearVideoChatHistory: (videoId) => request(`/api/chat/${videoId}/history`, { method: "DELETE" }),
    getAllChatHistory: () => request("/api/chat/history"),
    translateMessage: (messageId) => request(`/api/chat/messages/${messageId}/translate`, { method: "POST" }),
  };
})();

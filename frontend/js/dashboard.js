// Dashboard, New Video Analysis, My Videos, Chat History, and Settings Pages
window.VoxPages = window.VoxPages || {};

const ALLOWED_EXT = [".mp4", ".mkv", ".mov", ".avi", ".webm", ".mp3", ".wav", ".m4a", ".ogg", ".flac"];
const DEFAULT_LANGUAGES = ["English", "Urdu", "Hindi", "Roman Urdu", "Arabic", "Spanish", "French", "German"];
const MAX_UPLOAD_MB = 200;

function formatTimer(totalSeconds) {
  const sec = Math.max(0, Math.floor(totalSeconds || 0));
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

// Reusable live processing timer + 4-stage pipeline stepper
window.VoxPages.ProcessingTimerCard = function ProcessingTimerCard({
  job,
  language,
  onRetry,
  onReset,
}) {
  const { useEffect, useState } = React;
  const [elapsed, setElapsed] = useState(() => job.elapsed_seconds || 0);
  const estimatedTotal = job.estimated_total_seconds || 180;

  useEffect(() => {
    if (typeof job.elapsed_seconds === "number") {
      setElapsed((prev) => Math.max(prev, job.elapsed_seconds));
    }
  }, [job.elapsed_seconds]);

  useEffect(() => {
    if (job.status === "completed" || job.status === "failed") return;
    const tick = setInterval(() => setElapsed((prev) => prev + 1), 1000);
    return () => clearInterval(tick);
  }, [job.status]);

  const remaining = Math.max(0, estimatedTotal - elapsed);
  const pct = job.status === "pending" ? 8 : Math.min(94, Math.max(12, Math.round((elapsed / estimatedTotal) * 100)));

  // Highlight active pipeline stage based on backend state and elapsed progress
  const activeStep =
    job.status === "pending"
      ? 0
      : elapsed < estimatedTotal * 0.2
      ? 0
      : elapsed < estimatedTotal * 0.65
      ? 1
      : elapsed < estimatedTotal * 0.88
      ? 2
      : 3;

  const steps = [
    "1. Audio Prep",
    "2. Whisper Transcribe",
    "3. AI Summary",
    "4. RAG Vector Index",
  ];

  return (
    <div className="card timer-card">
      <div className="timer-pulse-ring">
        {job.status === "failed" ? (
          <span style={{ color: "var(--danger)", fontWeight: 700, fontSize: "1.4rem" }}>!</span>
        ) : (
          <div className="spinner" style={{ width: 28, height: 28 }} />
        )}
      </div>

      <span className={`badge badge-${job.status}`}>{job.status}</span>
      <h2 style={{ margin: "12px 0 6px" }}>
        {job.status === "failed" ? "Processing Failed" : "Preparing Your AI Summary"}
      </h2>
      <p style={{ color: "var(--text-muted)", fontSize: "0.92rem" }}>
        {job.processing_stage}
        {language ? ` (${language})` : ""}
      </p>

      {job.status !== "failed" ? (
        <>
          <div className="timer-grid">
            <div className="timer-tile">
              <div className="timer-tile-label">Elapsed Time</div>
              <div className="timer-tile-value">{formatTimer(elapsed)}</div>
              <div className="timer-tile-sub">Live processing timer</div>
            </div>
            <div className="timer-tile">
              <div className="timer-tile-label">Summary Ready In (Est.)</div>
              <div className="timer-tile-value accent">
                {remaining > 0 ? `~${formatTimer(remaining)}` : "Almost done"}
              </div>
              <div className="timer-tile-sub">
                {remaining > 0 ? "Based on media length & CPU speed" : "Finalizing AI summary & RAG index..."}
              </div>
            </div>
          </div>

          <div className="progress-track">
            <div className="progress-fill" style={{ width: `${pct}%` }} />
          </div>

          <div className="stage-stepper">
            {steps.map((label, idx) => (
              <div
                key={label}
                className={`stage-step ${idx < activeStep ? "done" : idx === activeStep ? "active" : ""}`}
              >
                {label}
              </div>
            ))}
          </div>
        </>
      ) : (
        <div style={{ marginTop: 18 }}>
          <div className="alert alert-error">{job.error_message || "Processing failed."}</div>
          <div style={{ display: "flex", gap: 10, justifyContent: "center" }}>
            {onRetry && (
              <button type="button" className="btn btn-primary" onClick={onRetry}>
                Retry Processing
              </button>
            )}
            {onReset && (
              <button type="button" className="btn btn-secondary" onClick={onReset}>
                Start Over
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
};

window.VoxPages.Dashboard = function Dashboard({ user, navigate }) {
  const { useEffect, useState } = React;
  const [videos, setVideos] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    window.VoxAPI.listVideos().then(setVideos).catch((e) => setError(e.message)).finally(() => setLoading(false));
  }, []);

  const completed = videos.filter((v) => v.status === "completed").length;
  const inProgress = videos.filter((v) => v.status === "pending" || v.status === "processing").length;

  return (
    <div>
      <div className="hero-banner">
        <div>
          <h1>Welcome back, {user ? user.name : "User"}</h1>
          <p>
            Turn YouTube videos and recordings into structured multilingual summaries, action items,
            and interactive RAG conversations.
          </p>
        </div>
        <button type="button" className="btn btn-hero" onClick={() => navigate("/analyze")}>
          + New Video Analysis
        </button>
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      <div className="stats-grid">
        <div className="card stat-card">
          <div>
            <span className="stat-label">Total Videos</span>
            <span className="stat-value">{videos.length}</span>
          </div>
          <div className="stat-icon-box">
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><rect x="2" y="6" width="15" height="12" rx="2"/><path d="M17 10l5-3v10l-5-3"/></svg>
          </div>
        </div>
        <div className="card stat-card">
          <div>
            <span className="stat-label">Completed Analyses</span>
            <span className="stat-value">{completed}</span>
          </div>
          <div className="stat-icon-box success">
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M20 6L9 17l-5-5"/></svg>
          </div>
        </div>
        <div className="card stat-card">
          <div>
            <span className="stat-label">Currently Processing</span>
            <span className="stat-value">{inProgress}</span>
          </div>
          <div className="stat-icon-box warning">
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>
          </div>
        </div>
      </div>

      <div className="card">
        <div className="page-header" style={{ marginBottom: 16 }}>
          <h2 style={{ fontSize: "1.15rem" }}>Recent Videos</h2>
          {videos.length > 0 && (
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate("/videos")}>
              View All
            </button>
          )}
        </div>

        {loading ? (
          <div className="empty-state"><div className="spinner" style={{ margin: "0 auto 10px" }} /><p>Loading your videos...</p></div>
        ) : videos.length === 0 ? (
          <div className="empty-state">
            <h3>No videos processed yet</h3>
            <p style={{ marginBottom: 16 }}>Upload a local media file or submit a YouTube URL to get started.</p>
            <button type="button" className="btn btn-primary" onClick={() => navigate("/analyze")}>
              Analyze Your First Video
            </button>
          </div>
        ) : (
          <div className="video-list">
            {videos.slice(0, 5).map((v) => (
              <div key={v.id} className="video-row">
                <div className="video-row-left">
                  <div className={`media-thumb ${v.source_type === "youtube" ? "youtube" : ""}`}>
                    {v.source_type === "youtube" ? (
                      <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor"><path d="M10 8l6 4-6 4V8z"/></svg>
                    ) : (
                      <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><path d="M14 2v6h6"/></svg>
                    )}
                  </div>
                  <div className="video-row-info">
                    <div className="video-row-title" dir="auto">{v.title}</div>
                    <div className="video-row-meta">
                      <span className={`badge badge-${v.status}`}><span className="badge-dot" />{v.status}</span>
                      <span className="badge badge-lang">{v.selected_language}</span>
                      <span>{v.source_type === "youtube" ? "YouTube" : "Upload"}</span>
                      <span>{new Date(v.created_at).toLocaleDateString()}</span>
                    </div>
                  </div>
                </div>
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate(`/videos/${v.id}`)}>
                  Open &rarr;
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};

window.VoxPages.Analyze = function Analyze({ navigate }) {
  const { useEffect, useRef, useState } = React;
  const fileRef = useRef(null);

  const [mode, setMode] = useState("youtube");
  const [url, setUrl] = useState("");
  const [file, setFile] = useState(null);
  const [dragging, setDragging] = useState(false);
  const [languages, setLanguages] = useState(DEFAULT_LANGUAGES);
  const [langFilter, setLangFilter] = useState("");
  const [language, setLanguage] = useState(() => localStorage.getItem("voxintel_default_lang") || "English");
  const [uploadProgress, setUploadProgress] = useState(0);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [job, setJob] = useState(null);

  useEffect(() => {
    window.VoxAPI.getLanguages().then((list) => list && list.length && setLanguages(list)).catch(() => {});
  }, []);

  useEffect(() => {
    if (!job || job.status === "failed") return;
    if (job.status === "completed") {
      navigate(`/videos/${job.id}`);
      return;
    }
    const timer = setInterval(async () => {
      try {
        const latest = await window.VoxAPI.getVideoStatus(job.id);
        setJob(latest);
        if (latest.status === "completed") {
          clearInterval(timer);
          navigate(`/videos/${latest.id}`);
        }
      } catch (err) {
        setError(err.message);
        clearInterval(timer);
      }
    }, 3000);
    return () => clearInterval(timer);
  }, [job]);

  function selectFile(selected) {
    setError("");
    if (!selected) return;
    const ext = "." + selected.name.split(".").pop().toLowerCase();
    if (!ALLOWED_EXT.includes(ext)) return setError(`Unsupported file type (${ext}). Allowed: ${ALLOWED_EXT.join(", ")}`);
    if (selected.size > MAX_UPLOAD_MB * 1024 * 1024) return setError(`File exceeds maximum size of ${MAX_UPLOAD_MB} MB.`);
    setFile(selected);
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    if (mode === "youtube") {
      try {
        const host = new URL(url.trim()).hostname.toLowerCase();
        if (!["youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"].includes(host)) throw new Error();
      } catch {
        return setError("Please enter a valid YouTube URL (youtube.com or youtu.be).");
      }
    } else if (!file) {
      return setError("Please select an audio or video file.");
    }

    setSubmitting(true);
    setUploadProgress(0);
    try {
      const created =
        mode === "youtube"
          ? await window.VoxAPI.submitYouTube(url.trim(), language)
          : await window.VoxAPI.uploadVideo(file, language, setUploadProgress);
      setJob(created);
    } catch (err) {
      setError(err.message || "Failed to start video processing.");
    } finally {
      setSubmitting(false);
    }
  }

  const filteredLangs = languages.filter((l) => l.toLowerCase().includes(langFilter.toLowerCase()));

  if (job) {
    const ProcessingTimerCard = window.VoxPages.ProcessingTimerCard;
    return (
      <ProcessingTimerCard
        job={job}
        language={language}
        onRetry={async () => setJob(await window.VoxAPI.retryVideo(job.id))}
        onReset={() => setJob(null)}
      />
    );
  }

  return (
    <div style={{ maxWidth: 740 }}>
      <div className="page-header">
        <div>
          <h1>New Video Analysis</h1>
          <p className="page-subtitle">Submit a YouTube link or upload local media, then choose your output language.</p>
        </div>
      </div>

      <div className="card">
        <div className="tabs">
          <button type="button" className={`tab-btn ${mode === "youtube" ? "active" : ""}`} onClick={() => { setMode("youtube"); setError(""); }}>YouTube URL</button>
          <button type="button" className={`tab-btn ${mode === "upload" ? "active" : ""}`} onClick={() => { setMode("upload"); setError(""); }}>Local File Upload</button>
        </div>

        {error && <div className="alert alert-error">{error}</div>}

        <form onSubmit={handleSubmit}>
          {mode === "youtube" ? (
            <div className="form-group">
              <label className="form-label" htmlFor="yt-url">YouTube Video URL</label>
              <input id="yt-url" type="url" className="input" placeholder="https://www.youtube.com/watch?v=..." value={url} onChange={(e) => setUrl(e.target.value)} required />
            </div>
          ) : (
            <div className="form-group">
              <label className="form-label">Audio or Video File (max {MAX_UPLOAD_MB} MB)</label>
              <div
                className={`dropzone ${dragging ? "dragging" : ""}`}
                onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
                onDragLeave={() => setDragging(false)}
                onDrop={(e) => { e.preventDefault(); setDragging(false); selectFile(e.dataTransfer.files && e.dataTransfer.files[0]); }}
                onClick={() => fileRef.current && fileRef.current.click()}
              >
                <input ref={fileRef} type="file" accept={ALLOWED_EXT.join(",")} style={{ display: "none" }} onChange={(e) => selectFile(e.target.files && e.target.files[0])} />
                {file ? (
                  <div>
                    <div className="dropzone-icon">
                      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M20 6L9 17l-5-5"/></svg>
                    </div>
                    <div style={{ fontWeight: 600 }}>{file.name}</div>
                    <div style={{ fontSize: "0.84rem", color: "var(--text-muted)", marginTop: 4 }}>{(file.size / (1024 * 1024)).toFixed(2)} MB — click to change</div>
                  </div>
                ) : (
                  <div>
                    <div className="dropzone-icon">
                      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>
                    </div>
                    <div style={{ fontWeight: 600, marginBottom: 4 }}>Drag &amp; drop a video or audio file here</div>
                    <div style={{ fontSize: "0.84rem", color: "var(--text-muted)" }}>or click to browse ({ALLOWED_EXT.join(", ")})</div>
                  </div>
                )}
              </div>
              {submitting && uploadProgress > 0 && (
                <div>
                  <div style={{ fontSize: "0.84rem", color: "var(--text-muted)", marginTop: 8 }}>Uploading: {uploadProgress}%</div>
                  <div className="progress-track"><div className="progress-fill" style={{ width: `${uploadProgress}%` }} /></div>
                </div>
              )}
            </div>
          )}

          <div className="form-group">
            <label className="form-label" htmlFor="lang-select">Output Language</label>
            <div className="lang-chips">
              {languages.map((l) => (
                <button
                  key={l}
                  type="button"
                  className={`lang-chip ${language === l ? "active" : ""}`}
                  onClick={() => setLanguage(l)}
                >
                  {l}
                </button>
              ))}
            </div>
            <input type="text" className="input" placeholder="Or search languages..." value={langFilter} onChange={(e) => setLangFilter(e.target.value)} style={{ marginBottom: 8 }} />
            <select id="lang-select" className="select" value={language} onChange={(e) => setLanguage(e.target.value)}>
              {(filteredLangs.length ? filteredLangs : languages).map((l) => <option key={l} value={l}>{l}</option>)}
            </select>
          </div>

          <button type="submit" className="btn btn-primary btn-full" disabled={submitting}>
            {submitting ? (mode === "upload" ? `Uploading (${uploadProgress}%)...` : "Submitting...") : "Analyze Video"}
          </button>
        </form>
      </div>
    </div>
  );
};

window.VoxPages.Videos = function Videos({ navigate }) {
  const { useEffect, useState } = React;
  const [videos, setVideos] = useState([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [deletingId, setDeletingId] = useState(null);

  useEffect(() => {
    window.VoxAPI.listVideos().then(setVideos).catch((e) => setError(e.message)).finally(() => setLoading(false));
  }, []);

  async function handleDelete(id) {
    if (!window.confirm("Delete this video, transcript, ChromaDB index, and chat history?")) return;
    setDeletingId(id);
    try {
      await window.VoxAPI.deleteVideo(id);
      setVideos((prev) => prev.filter((v) => v.id !== id));
    } catch (e) {
      setError(e.message);
    } finally {
      setDeletingId(null);
    }
  }

  const filtered = videos.filter(
    (v) => v.title.toLowerCase().includes(search.toLowerCase()) || v.selected_language.toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>My Videos</h1>
          <p className="page-subtitle">Revisit your processed videos, summaries, and chat sessions.</p>
        </div>
        <button type="button" className="btn btn-primary" onClick={() => navigate("/analyze")}>+ New Video Analysis</button>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      <div className="form-group" style={{ maxWidth: 360 }}>
        <input className="input" placeholder="Search by title or language..." value={search} onChange={(e) => setSearch(e.target.value)} />
      </div>

      {loading ? (
        <div className="card empty-state"><div className="spinner" style={{ margin: "0 auto 10px" }} /><p>Loading videos...</p></div>
      ) : filtered.length === 0 ? (
        <div className="card empty-state">
          <h3>No matching videos</h3>
          <p style={{ marginBottom: 16 }}>{videos.length === 0 ? "You haven't analyzed any videos yet." : "Try another search term."}</p>
          {videos.length === 0 && <button type="button" className="btn btn-primary" onClick={() => navigate("/analyze")}>Analyze a Video</button>}
        </div>
      ) : (
        <div className="video-list">
          {filtered.map((v) => (
            <div key={v.id} className="video-row">
              <div className="video-row-info">
                <div className="video-row-title" dir="auto">{v.title}</div>
                <div className="video-row-meta">
                  <span className={`badge badge-${v.status}`}>{v.status}</span>
                  <span className="badge badge-lang">{v.selected_language}</span>
                  <span>{v.source_type === "youtube" ? "YouTube" : "Local Upload"}</span>
                  <span>{new Date(v.created_at).toLocaleString()}</span>
                </div>
              </div>
              <div className="video-row-actions">
                <button type="button" className="btn btn-primary btn-sm" onClick={() => navigate(`/videos/${v.id}`)}>View & Chat</button>
                <button type="button" className="btn btn-danger btn-sm" disabled={deletingId === v.id} onClick={() => handleDelete(v.id)}>
                  {deletingId === v.id ? "Deleting..." : "Delete"}
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

window.VoxPages.ChatHistory = function ChatHistory({ navigate }) {
  const { useEffect, useState } = React;
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    window.VoxAPI.getAllChatHistory().then(setHistory).catch((e) => setError(e.message)).finally(() => setLoading(false));
  }, []);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Chat History</h1>
          <p className="page-subtitle">Your recent questions and AI answers across all videos.</p>
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      {loading ? (
        <div className="card empty-state"><div className="spinner" style={{ margin: "0 auto 10px" }} /><p>Loading chat history...</p></div>
      ) : history.length === 0 ? (
        <div className="card empty-state">
          <h3>No chat history yet</h3>
          <p style={{ marginBottom: 16 }}>Open any completed video to start chatting with its transcript.</p>
          <button type="button" className="btn btn-primary" onClick={() => navigate("/videos")}>Go to My Videos</button>
        </div>
      ) : (
        <div className="video-list">
          {history.map((item) => (
            <div key={item.id} className="card">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8, marginBottom: 10 }}>
                <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                  <strong dir="auto">{item.video_title || `Video #${item.video_id}`}</strong>
                  {item.selected_language && <span className="badge badge-lang">{item.selected_language}</span>}
                </div>
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate(`/videos/${item.video_id}`)}>
                  Open Chat
                </button>
              </div>
              <div style={{ marginBottom: 8 }} dir="auto"><strong>Q:</strong> {item.question}</div>
              <div className="insight-body" dir="auto"><strong>A:</strong> {item.answer}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

window.VoxPages.Settings = function Settings({ user, theme, toggleTheme }) {
  const { useState } = React;
  const [defaultLang, setDefaultLang] = useState(() => localStorage.getItem("voxintel_default_lang") || "English");
  const [saved, setSaved] = useState(false);

  function saveLanguage(lang) {
    setDefaultLang(lang);
    localStorage.setItem("voxintel_default_lang", lang);
    setSaved(true);
    setTimeout(() => setSaved(false), 1800);
  }

  return (
    <div style={{ maxWidth: 620 }}>
      <div className="page-header">
        <div>
          <h1>Settings</h1>
          <p className="page-subtitle">Manage your account and workspace preferences.</p>
        </div>
      </div>

      {saved && <div className="alert alert-success">Preferences saved.</div>}

      <div className="card" style={{ marginBottom: 18 }}>
        <h3 style={{ marginBottom: 14 }}>Account</h3>
        <div className="form-group">
          <label className="form-label">Full Name</label>
          <input className="input" value={user ? user.name : ""} disabled />
        </div>
        <div className="form-group">
          <label className="form-label">Username</label>
          <input className="input" value={user ? user.username : ""} disabled />
        </div>
        <div className="form-group" style={{ marginBottom: 0 }}>
          <label className="form-label">Email</label>
          <input className="input" value={user ? user.email : ""} disabled />
        </div>
      </div>

      <div className="card">
        <h3 style={{ marginBottom: 14 }}>Preferences</h3>
        <div className="form-group">
          <label className="form-label" htmlFor="default-lang">Default Output Language</label>
          <select id="default-lang" className="select" value={defaultLang} onChange={(e) => saveLanguage(e.target.value)}>
            {DEFAULT_LANGUAGES.map((l) => <option key={l} value={l}>{l}</option>)}
          </select>
        </div>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <div>
            <div style={{ fontWeight: 500 }}>Appearance</div>
            <div style={{ fontSize: "0.84rem", color: "var(--text-muted)" }}>Current theme: {theme === "light" ? "Light" : "Dark"}</div>
          </div>
          <button type="button" className="btn btn-secondary" onClick={toggleTheme}>
            Switch to {theme === "light" ? "Dark" : "Light"} Mode
          </button>
        </div>
      </div>
    </div>
  );
};

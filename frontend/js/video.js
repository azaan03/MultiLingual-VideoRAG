// Video Results Page & Multilingual RAG Chatbot
window.VoxPages = window.VoxPages || {};

window.VoxPages.VideoDetail = function VideoDetail({ videoId, navigate }) {
  const { useEffect, useRef, useState } = React;
  const bottomRef = useRef(null);

  const [video, setVideo] = useState(null);
  const [liveTiming, setLiveTiming] = useState({ elapsed_seconds: 0, estimated_total_seconds: 180 });
  const [transcript, setTranscript] = useState("");
  const [englishTranscript, setEnglishTranscript] = useState("");
  const [transcriptMode, setTranscriptMode] = useState("english");
  const [loadingTranscript, setLoadingTranscript] = useState(false);
  const [showTranscript, setShowTranscript] = useState(false);
  const [activeTab, setActiveTab] = useState("summary");
  const [checked, setChecked] = useState({});
  const [copied, setCopied] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [messages, setMessages] = useState([]);
  const [question, setQuestion] = useState("");
  const [sending, setSending] = useState(false);
  const [chatError, setChatError] = useState("");
  const [translations, setTranslations] = useState({});
  const [showEnglish, setShowEnglish] = useState({});
  const [translatingId, setTranslatingId] = useState(null);

  function parseLines(text) {
    return (text || "")
      .split(/\n+/)
      .map((l) => l.replace(/^\s*([\d]+[.)]|[-*•])\s*/, "").trim())
      .filter(Boolean);
  }

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    window.VoxAPI.getVideo(videoId)
      .then((data) => {
        if (!active) return;
        setVideo(data);
        if (data.status === "completed") {
          window.VoxAPI.getVideoChatHistory(videoId).then((h) => active && setMessages(h)).catch(() => {});
        }
      })
      .catch((e) => active && setError(e.message))
      .finally(() => active && setLoading(false));
    return () => { active = false; };
  }, [videoId]);

  useEffect(() => {
    if (!video || (video.status !== "pending" && video.status !== "processing")) return;
    window.VoxAPI.getVideoStatus(videoId).then((st) => {
      setLiveTiming({
        elapsed_seconds: st.elapsed_seconds || 0,
        estimated_total_seconds: st.estimated_total_seconds || 180,
      });
    }).catch(() => {});

    const timer = setInterval(async () => {
      try {
        const st = await window.VoxAPI.getVideoStatus(videoId);
        setLiveTiming({
          elapsed_seconds: st.elapsed_seconds || 0,
          estimated_total_seconds: st.estimated_total_seconds || 180,
        });
        if (st.status === "completed" || st.status === "failed") {
          clearInterval(timer);
          const updated = await window.VoxAPI.getVideo(videoId);
          setVideo(updated);
          if (updated.status === "completed") {
            window.VoxAPI.getVideoChatHistory(videoId).then(setMessages).catch(() => {});
          }
        }
      } catch {
        clearInterval(timer);
      }
    }, 3000);
    return () => clearInterval(timer);
  }, [video, videoId]);

  useEffect(() => {
    if (bottomRef.current) bottomRef.current.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  async function toggleTranscript() {
    const nextShow = !showTranscript;
    setShowTranscript(nextShow);
    if (nextShow && !englishTranscript && video && video.status === "completed") {
      setLoadingTranscript(true);
      try {
        const res = await window.VoxAPI.getVideoTranscriptEnglish(video.id);
        setEnglishTranscript(res.content);
        setTranscriptMode("english");
      } catch (e) {
        setError(e.message);
      } finally {
        setLoadingTranscript(false);
      }
    }
  }

  async function switchTranscriptView() {
    if (transcriptMode === "english") {
      if (!transcript && video) {
        setLoadingTranscript(true);
        try {
          const res = await window.VoxAPI.getVideoTranscript(video.id);
          setTranscript(res.content);
        } catch (e) {
          setError(e.message);
        } finally {
          setLoadingTranscript(false);
        }
      }
      setTranscriptMode("original");
    } else {
      setTranscriptMode("english");
    }
  }

  async function copyText(key, text) {
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
      setCopied(key);
      setTimeout(() => setCopied(""), 1500);
    } catch {}
  }

  async function sendQuestion(text) {
    const q = (text !== undefined ? text : question).trim();
    if (!q || sending) return;
    setQuestion("");
    setChatError("");
    setSending(true);
    try {
      const saved = await window.VoxAPI.askQuestion(video.id, q);
      setMessages((prev) => [...prev, saved]);
    } catch (e) {
      setChatError(e.message || "Failed to get AI response.");
    } finally {
      setSending(false);
    }
  }

  async function clearChat() {
    if (!messages.length) return;
    try {
      await window.VoxAPI.clearVideoChatHistory(video.id);
      setMessages([]);
      setTranslations({});
      setShowEnglish({});
    } catch (e) {
      setChatError(e.message);
    }
  }

  async function toggleTranslate(msg) {
    if (showEnglish[msg.id]) {
      setShowEnglish((prev) => Object.assign({}, prev, { [msg.id]: false }));
      return;
    }

    if (translations[msg.id]) {
      setShowEnglish((prev) => Object.assign({}, prev, { [msg.id]: true }));
      return;
    }

    setChatError("");
    setTranslatingId(msg.id);
    try {
      const res = await window.VoxAPI.translateMessage(msg.id);
      setTranslations((prev) => Object.assign({}, prev, { [msg.id]: res.english_translation }));
      setShowEnglish((prev) => Object.assign({}, prev, { [msg.id]: true }));
    } catch (e) {
      setChatError(e.message || "Translation failed.");
    } finally {
      setTranslatingId(null);
    }
  }

  if (loading) {
    return <div className="card empty-state"><div className="spinner" style={{ margin: "0 auto 10px" }} /><p>Loading video analysis...</p></div>;
  }
  if (error || !video) {
    return <div className="card"><div className="alert alert-error">{error || "Video not found."}</div><button type="button" className="btn btn-secondary" onClick={() => navigate("/videos")}>Back</button></div>;
  }

  function renderFormattedText(text) {
    if (!text) return <div className="insight-body">No summary available.</div>;
    const lines = text.split("\n").map((l) => l.trim()).filter(Boolean);
    function renderBold(str) {
      return str.split(/(\*\*.*?\*\*)/g).map((part, idx) =>
        part.startsWith("**") && part.endsWith("**")
          ? <strong key={idx} style={{ color: "var(--text)" }}>{part.slice(2, -2)}</strong>
          : part
      );
    }
    return (
      <div className="summary-formatted">
        {lines.map((line, i) => {
          if (/^#{1,3}\s/.test(line) || (/^\*\*.*\*\*$/.test(line) && !line.startsWith("-"))) {
            return <div key={i} className="summary-heading">{line.replace(/^#{1,3}\s*/, "").replace(/^\*\*|\*\*$/g, "")}</div>;
          }
          if (/^[-*•]\s+/.test(line)) {
            return (
              <div key={i} className="summary-bullet">
                <span className="summary-dot" />
                <span>{renderBold(line.replace(/^[-*•]\s+/, ""))}</span>
              </div>
            );
          }
          return <div key={i}>{renderBold(line)}</div>;
        })}
      </div>
    );
  }

  const actions = parseLines(video.action_items);
  const decisions = parseLines(video.key_decisions);
  const ProcessingTimerCard = window.VoxPages.ProcessingTimerCard;

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 dir="auto">{video.title}</h1>
          <div className="video-row-meta" style={{ marginTop: 8 }}>
            <span className={`badge badge-${video.status}`}>{video.status}</span>
            <span className="badge badge-lang">{video.selected_language}</span>
            <span>{video.source_reference}</span>
            <span>{new Date(video.created_at).toLocaleString()}</span>
          </div>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate("/videos")}>Back</button>
          <button
            type="button"
            className="btn btn-danger btn-sm"
            onClick={async () => {
              if (!window.confirm("Delete this video and all data?")) return;
              await window.VoxAPI.deleteVideo(video.id);
              navigate("/videos");
            }}
          >
            Delete
          </button>
        </div>
      </div>

      {video.status === "pending" || video.status === "processing" ? (
        <ProcessingTimerCard
          job={Object.assign({}, video, liveTiming)}
          language={video.selected_language}
        />
      ) : video.status === "failed" ? (
        <ProcessingTimerCard
          job={Object.assign({}, video, liveTiming)}
          language={video.selected_language}
          onRetry={async () => setVideo(Object.assign({}, video, await window.VoxAPI.retryVideo(video.id)))}
        />
      ) : (
        <div className="results-grid">
          <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
            <div className="card">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10 }}>
                <div className="tabs" style={{ marginBottom: 0 }}>
                  {[["summary", "AI Summary"], ["actions", "Action Items"], ["decisions", "Key Decisions"], ["questions", "Open Questions"]].map(([k, label]) => (
                    <button key={k} type="button" className={`tab-btn ${activeTab === k ? "active" : ""}`} onClick={() => setActiveTab(k)}>{label}</button>
                  ))}
                </div>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => copyText(activeTab, { summary: video.summary, actions: video.action_items, decisions: video.key_decisions, questions: video.open_questions }[activeTab])}
                >
                  {copied === activeTab ? "Copied!" : "Copy"}
                </button>
              </div>

              <div style={{ marginTop: 18 }} dir="auto">
                {activeTab === "summary" && renderFormattedText(video.summary)}
                {activeTab === "actions" && (
                  actions.length ? (
                    <ul className="checklist">
                      {actions.map((item, i) => (
                        <li key={i} className={`checklist-item ${checked[i] ? "done" : ""}`}>
                          <input type="checkbox" checked={Boolean(checked[i])} onChange={() => setChecked((p) => Object.assign({}, p, { [i]: !p[i] }))} style={{ marginTop: 4 }} />
                          <span>{item}</span>
                        </li>
                      ))}
                    </ul>
                  ) : <div className="insight-body">{video.action_items || "No action items found."}</div>
                )}
                {activeTab === "decisions" && (
                  decisions.length ? decisions.map((d, i) => (
                    <div key={i} className="decision-card">
                      <span className="decision-num">{i + 1}</span>
                      <span>{d}</span>
                    </div>
                  )) : <div className="insight-body">{video.key_decisions || "No key decisions found."}</div>
                )}
                {activeTab === "questions" && <div className="insight-body">{video.open_questions || "No open questions found."}</div>}
              </div>
            </div>

            <div className="card">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10 }}>
                <h3 style={{ fontSize: "1rem" }}>
                  {showTranscript && transcriptMode === "original" ? "Original Transcript" : "Transcript (English)"}
                </h3>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  {showTranscript && (
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={switchTranscriptView}
                      disabled={loadingTranscript}
                    >
                      {transcriptMode === "english" ? "Show Original Script" : "Show English"}
                    </button>
                  )}
                  {showTranscript && (transcriptMode === "english" ? englishTranscript : transcript) && (
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => copyText("transcript", transcriptMode === "english" ? englishTranscript : transcript)}
                    >
                      {copied === "transcript" ? "Copied!" : "Copy"}
                    </button>
                  )}
                  <button type="button" className="btn btn-secondary btn-sm" onClick={toggleTranscript}>
                    {showTranscript ? "Hide Transcript" : "Expand Transcript"}
                  </button>
                </div>
              </div>
              {showTranscript && (
                <div
                  className="insight-body"
                  dir={transcriptMode === "english" ? "ltr" : "auto"}
                  style={{ marginTop: 14, maxHeight: 320, overflowY: "auto" }}
                >
                  {loadingTranscript
                    ? "Loading English transcript..."
                    : (transcriptMode === "english" ? englishTranscript : transcript) || "Transcript not available."}
                </div>
              )}
            </div>
          </div>

          <section className="card chat-panel">
            <div className="chat-header">
              <div>
                <h3 style={{ fontSize: "1rem" }}>Multilingual AI Chatbot</h3>
                <span className="badge badge-lang" style={{ marginTop: 4 }}>Replies in {video.selected_language}</span>
              </div>
              <button type="button" className="btn btn-secondary btn-sm" onClick={clearChat} disabled={sending || !messages.length}>New Chat</button>
            </div>

            <div className="chat-messages">
              {messages.length === 0 ? (
                <div className="empty-state">
                  <h3>Ask anything about this video</h3>
                  <p>Ask in English, Urdu, Hindi, or Roman Urdu — answers stay grounded in the transcript and reply in {video.selected_language}.</p>
                </div>
              ) : (
                messages.map((m) => {
                  const viewingEnglish = Boolean(showEnglish[m.id] && translations[m.id]);
                  const displayedText = viewingEnglish ? translations[m.id] : m.answer;
                  const isTranslating = translatingId === m.id;
                  return (
                    <div key={m.id} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                      <div className="chat-row user">
                        <span className="chat-avatar user">You</span>
                        <div className="chat-bubble-wrap user">
                          <div className="chat-bubble user" dir="auto">{m.question}</div>
                        </div>
                      </div>
                      <div className="chat-row assistant">
                        <span className="chat-avatar ai">AI</span>
                        <div className="chat-bubble-wrap assistant">
                          <div className="chat-bubble assistant" dir={viewingEnglish ? "ltr" : "auto"}>
                            <div className="chat-bubble-label">
                              {viewingEnglish ? "English Translation" : `Original Response · ${video.selected_language}`}
                            </div>
                            {displayedText}
                          </div>
                          <div className="chat-actions">
                            {video.selected_language.toLowerCase() !== "english" && (
                              <button
                                type="button"
                                className="btn btn-secondary btn-xs"
                                onClick={() => toggleTranslate(m)}
                                disabled={isTranslating}
                              >
                                {isTranslating
                                  ? "Translating..."
                                  : viewingEnglish
                                  ? "Show Original"
                                  : "Translate to English"}
                              </button>
                            )}
                            <button
                              type="button"
                              className="btn btn-secondary btn-xs"
                              onClick={() => copyText(`m_${m.id}`, displayedText)}
                            >
                              {copied === `m_${m.id}` ? "Copied!" : "Copy"}
                            </button>
                          </div>
                        </div>
                      </div>
                    </div>
                  );
                })
              )}
              {sending && (
                <div className="chat-bubble-wrap assistant">
                  <div className="chat-bubble assistant" style={{ display: "flex", alignItems: "center", gap: 10 }}>
                    <span className="typing-dots"><span /><span /><span /></span>
                    <span>Searching transcript...</span>
                  </div>
                </div>
              )}
              {chatError && <div className="alert alert-error">{chatError}</div>}
              <div ref={bottomRef} />
            </div>

            {video.suggested_questions && video.suggested_questions.length > 0 && messages.length === 0 && (
              <div className="chat-suggestions">
                {video.suggested_questions.map((sq, i) => (
                  <button key={i} type="button" className="suggestion-chip" onClick={() => sendQuestion(sq)} disabled={sending}>{sq}</button>
                ))}
              </div>
            )}

            <div className="chat-input-bar">
              <textarea
                className="textarea"
                rows={1}
                placeholder="Ask a question (Enter to send)..."
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendQuestion(); } }}
                disabled={sending}
              />
              <button type="button" className="btn btn-primary" onClick={() => sendQuestion()} disabled={sending || !question.trim()}>Send</button>
            </div>
          </section>
        </div>
      )}
    </div>
  );
};

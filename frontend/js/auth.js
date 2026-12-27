// Professional Split-Screen Login and Registration Page
window.VoxPages = window.VoxPages || {};

window.VoxPages.AuthPage = function AuthPage({ mode, onAuth, navigate }) {
  const { useState } = React;
  const isRegister = mode === "register";

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [rememberMe, setRememberMe] = useState(true);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");

    if (isRegister) {
      if (name.trim().length < 2) return setError("Full name must be at least 2 characters.");
      if (password.length < 8) return setError("Password must be at least 8 characters.");
      if (password !== confirmPassword) return setError("Passwords do not match.");
    } else if (!email.trim() || !password) {
      return setError("Please enter both email and password.");
    }

    setSubmitting(true);
    try {
      const data = isRegister
        ? await window.VoxAPI.register({ name: name.trim(), email: email.trim(), password })
        : await window.VoxAPI.login({ email: email.trim(), password, remember_me: rememberMe });
      window.VoxAPI.setToken(data.access_token, isRegister ? true : rememberMe);
      onAuth(data.user);
      navigate("/dashboard");
    } catch (err) {
      setError(err.message || "Authentication failed.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="auth-split">
      <div className="auth-showcase">
        <div className="brand-mark" style={{ color: "#ffffff" }}>
          <span className="brand-icon">MA</span>
          <span>Multilingual AI</span>
        </div>

        <div className="auth-showcase-hero">
          <h2>Turn any video into multilingual intelligence.</h2>
          <p>
            Upload meetings, lectures, or YouTube videos and get structured summaries, action items,
            key decisions, and a grounded RAG chatbot in Urdu, English, Hindi, Arabic &amp; more.
          </p>
          <ul className="auth-feature-list">
            <li className="auth-feature-item">
              <span className="auth-feature-dot">1</span>
              <span>Ultra-fast Whisper transcription &amp; English transcript view</span>
            </li>
            <li className="auth-feature-item">
              <span className="auth-feature-dot">2</span>
              <span>Structured summaries, checklists, decisions &amp; open questions</span>
            </li>
            <li className="auth-feature-item">
              <span className="auth-feature-dot">3</span>
              <span>Private per-video RAG chatbot with one-click English translation</span>
            </li>
          </ul>
        </div>

        <div style={{ fontSize: "0.82rem", color: "rgba(255,255,255,0.65)" }}>
          Private per-user workspace · ChromaDB Vector Search · Groq LPU Powered
        </div>
      </div>

      <div className="auth-pane">
        <div className="card auth-card">
          <div className="auth-header">
            <div className="brand-mark">
              <span className="brand-icon">MA</span>
              <span>Multilingual AI</span>
            </div>
            <h1>{isRegister ? "Create your account" : "Welcome back"}</h1>
            <p>
              {isRegister
                ? "Start analyzing videos in your preferred language."
                : "Sign in to access your videos and AI conversations."}
            </p>
          </div>

          {error && <div className="alert alert-error">{error}</div>}

          <form onSubmit={handleSubmit}>
            {isRegister && (
              <div className="form-group">
                <label className="form-label" htmlFor="auth-name">Full Name</label>
                <input
                  id="auth-name"
                  type="text"
                  className="input"
                  placeholder="Azaan Farooqi"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  required
                />
              </div>
            )}

            <div className="form-group">
              <label className="form-label" htmlFor="auth-email">Email</label>
              <input
                id="auth-email"
                type="email"
                className="input"
                placeholder="you@example.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
            </div>

            <div className="form-group">
              <label className="form-label" htmlFor="auth-password">Password</label>
              <div className="password-wrap">
                <input
                  id="auth-password"
                  type={showPassword ? "text" : "password"}
                  className="input"
                  placeholder={isRegister ? "Minimum 8 characters" : "Enter your password"}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                />
                <button
                  type="button"
                  className="password-toggle"
                  onClick={() => setShowPassword((p) => !p)}
                >
                  {showPassword ? "Hide" : "Show"}
                </button>
              </div>
            </div>

            {isRegister ? (
              <div className="form-group">
                <label className="form-label" htmlFor="auth-confirm">Confirm Password</label>
                <input
                  id="auth-confirm"
                  type={showPassword ? "text" : "password"}
                  className="input"
                  placeholder="Re-enter your password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  required
                />
              </div>
            ) : (
              <label className="checkbox-row">
                <input
                  type="checkbox"
                  checked={rememberMe}
                  onChange={(e) => setRememberMe(e.target.checked)}
                />
                <span>Remember me for 7 days</span>
              </label>
            )}

            <button type="submit" className="btn btn-primary btn-full" disabled={submitting}>
              {submitting
                ? isRegister ? "Creating account..." : "Signing in..."
                : isRegister ? "Create Account" : "Sign In"}
            </button>
          </form>

          <div className="auth-footer">
            {isRegister ? (
              <>Already have an account? <a onClick={() => navigate("/login")}>Sign in</a></>
            ) : (
              <>Don't have an account? <a onClick={() => navigate("/register")}>Create one</a></>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

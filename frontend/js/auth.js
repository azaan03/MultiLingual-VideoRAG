// Authentication Screens: Username Login, 2-Step Email OTP Registration, Forgot & Reset Password
window.VoxPages = window.VoxPages || {};

window.VoxPages.AuthPage = function AuthPage({ mode, resetToken, onAuth, navigate }) {
  const { useState } = React;
  const isRegister = mode === "register";
  const isForgot = mode === "forgot";
  const isReset = mode === "reset";

  const [name, setName] = useState("");
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [otp, setOtp] = useState("");
  const [otpStep, setOtpStep] = useState(false);

  const [showPassword, setShowPassword] = useState(false);
  const [rememberMe, setRememberMe] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [submitting, setSubmitting] = useState(false);

  function resetAlerts() {
    setError("");
    setSuccess("");
  }

  async function handleSendOtp(e) {
    if (e) e.preventDefault();
    resetAlerts();

    if (name.trim().length < 2) return setError("Full name must be at least 2 characters.");
    if (!/^[a-zA-Z0-9_.-]{3,50}$/.test(username.trim())) {
      return setError("Username must be 3–50 characters (letters, numbers, _, ., -).");
    }
    if (!email.trim()) return setError("Please enter a valid email address.");
    if (password.length < 8) return setError("Password must be at least 8 characters.");
    if (password !== confirmPassword) return setError("Passwords do not match.");

    setSubmitting(true);
    try {
      const res = await window.VoxAPI.sendOtp({
        name: name.trim(),
        username: username.trim().toLowerCase(),
        email: email.trim().toLowerCase(),
      });
      setOtpStep(true);
      setSuccess(res.message || `Verification OTP sent to ${email.trim()}.`);
    } catch (err) {
      setError(err.message || "Could not send verification OTP.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleVerifyAndRegister(e) {
    e.preventDefault();
    resetAlerts();
    if (!/^\d{6}$/.test(otp.trim())) {
      return setError("Please enter the 6-digit OTP sent to your email.");
    }

    setSubmitting(true);
    try {
      const data = await window.VoxAPI.register({
        name: name.trim(),
        username: username.trim().toLowerCase(),
        email: email.trim().toLowerCase(),
        password,
        otp: otp.trim(),
      });
      window.VoxAPI.setToken(data.access_token, true);
      onAuth(data.user);
      navigate("/dashboard");
    } catch (err) {
      setError(err.message || "OTP verification failed.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleLogin(e) {
    e.preventDefault();
    resetAlerts();
    if (!username.trim() || !password) {
      return setError("Please enter both username and password.");
    }

    setSubmitting(true);
    try {
      const data = await window.VoxAPI.login({
        username: username.trim(),
        password,
        remember_me: rememberMe,
      });
      window.VoxAPI.setToken(data.access_token, rememberMe);
      onAuth(data.user);
      navigate("/dashboard");
    } catch (err) {
      setError(err.message || "Invalid username or password.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleForgotPassword(e) {
    e.preventDefault();
    resetAlerts();
    if (!email.trim()) return setError("Please enter your registered email address.");

    setSubmitting(true);
    try {
      const res = await window.VoxAPI.forgotPassword(email.trim());
      setSuccess(res.message || "If an account exists with this email, a password reset link has been sent.");
    } catch (err) {
      setError(err.message || "Could not send reset link.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleResetPassword(e) {
    e.preventDefault();
    resetAlerts();
    if (!resetToken) return setError("Missing password reset token. Please use the link from your email.");
    if (password.length < 8) return setError("New password must be at least 8 characters.");
    if (password !== confirmPassword) return setError("Passwords do not match.");

    setSubmitting(true);
    try {
      const res = await window.VoxAPI.resetPassword(resetToken, password);
      setSuccess(res.message || "Password updated successfully. Redirecting to sign in...");
      setPassword("");
      setConfirmPassword("");
      setTimeout(() => navigate("/login"), 1800);
    } catch (err) {
      setError(err.message || "Failed to reset password.");
    } finally {
      setSubmitting(false);
    }
  }

  const heading = isForgot
    ? "Forgot your password?"
    : isReset
    ? "Set a new password"
    : isRegister
    ? otpStep ? "Verify your email" : "Create your account"
    : "Welcome back";

  const subheading = isForgot
    ? "Enter your email and we will send you a secure password reset link."
    : isReset
    ? "Enter a strong new password for your Multilingual AI account."
    : isRegister
    ? otpStep
      ? `Enter the 6-digit verification OTP sent to ${email}.`
      : "Verify your email via OTP before creating your account."
    : "Sign in with your username and password.";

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
            <h1>{heading}</h1>
            <p>{subheading}</p>
          </div>

          {error && <div className="alert alert-error">{error}</div>}
          {success && <div className="alert alert-success">{success}</div>}

          {/* --- FORGOT PASSWORD FORM --- */}
          {isForgot && (
            <form onSubmit={handleForgotPassword}>
              <div className="form-group">
                <label className="form-label" htmlFor="forgot-email">Email</label>
                <input
                  id="forgot-email"
                  type="email"
                  className="input"
                  placeholder="you@example.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                />
              </div>
              <button type="submit" className="btn btn-primary btn-full" disabled={submitting}>
                {submitting ? "Sending reset link..." : "Send Reset Link"}
              </button>
              <div className="auth-footer">
                Remember your password? <a onClick={() => navigate("/login")}>Back to Sign in</a>
              </div>
            </form>
          )}

          {/* --- RESET PASSWORD FORM --- */}
          {isReset && (
            <form onSubmit={handleResetPassword}>
              <div className="form-group">
                <label className="form-label" htmlFor="reset-password">New Password</label>
                <div className="password-wrap">
                  <input
                    id="reset-password"
                    type={showPassword ? "text" : "password"}
                    className="input"
                    placeholder="Minimum 8 characters"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    required
                  />
                  <button type="button" className="password-toggle" onClick={() => setShowPassword((p) => !p)}>
                    {showPassword ? "Hide" : "Show"}
                  </button>
                </div>
              </div>
              <div className="form-group">
                <label className="form-label" htmlFor="reset-confirm">Confirm New Password</label>
                <input
                  id="reset-confirm"
                  type={showPassword ? "text" : "password"}
                  className="input"
                  placeholder="Re-enter your new password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  required
                />
              </div>
              <button type="submit" className="btn btn-primary btn-full" disabled={submitting}>
                {submitting ? "Updating password..." : "Reset Password"}
              </button>
              <div className="auth-footer">
                <a onClick={() => navigate("/login")}>Back to Sign in</a>
              </div>
            </form>
          )}

          {/* --- REGISTER: STEP 1 (ACCOUNT DETAILS -> SEND OTP) --- */}
          {isRegister && !otpStep && (
            <form onSubmit={handleSendOtp}>
              <div className="form-group">
                <label className="form-label" htmlFor="auth-name">Full Name</label>
                <input
                  id="auth-name"
                  type="text"
                  className="input"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  required
                />
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="auth-username">Username</label>
                <input
                  id="auth-username"
                  type="text"
                  className="input"
                  placeholder="Choose a unique username"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  required
                />
              </div>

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
                    placeholder="Minimum 8 characters"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    required
                  />
                  <button type="button" className="password-toggle" onClick={() => setShowPassword((p) => !p)}>
                    {showPassword ? "Hide" : "Show"}
                  </button>
                </div>
              </div>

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

              <button type="submit" className="btn btn-primary btn-full" disabled={submitting}>
                {submitting ? "Sending OTP..." : "Send Verification OTP"}
              </button>

              <div className="auth-footer">
                Already have an account? <a onClick={() => navigate("/login")}>Sign in</a>
              </div>
            </form>
          )}

          {/* --- REGISTER: STEP 2 (VERIFY 6-DIGIT OTP -> CREATE ACCOUNT) --- */}
          {isRegister && otpStep && (
            <form onSubmit={handleVerifyAndRegister}>
              <div className="form-group">
                <label className="form-label" htmlFor="auth-otp">6-Digit Email OTP</label>
                <input
                  id="auth-otp"
                  type="text"
                  inputMode="numeric"
                  maxLength={6}
                  className="input"
                  placeholder="000000"
                  value={otp}
                  onChange={(e) => setOtp(e.target.value.replace(/\D/g, "").slice(0, 6))}
                  style={{ textAlign: "center", fontSize: "1.35rem", letterSpacing: "0.35em", fontWeight: 700 }}
                  required
                />
              </div>

              <button type="submit" className="btn btn-primary btn-full" disabled={submitting || otp.length !== 6}>
                {submitting ? "Verifying & creating account..." : "Verify OTP & Create Account"}
              </button>

              <div style={{ display: "flex", justifyContent: "space-between", marginTop: 14, fontSize: "0.86rem" }}>
                <a onClick={() => { setOtpStep(false); setOtp(""); resetAlerts(); }}>&larr; Edit details</a>
                <a onClick={() => !submitting && handleSendOtp()}>Resend OTP</a>
              </div>
            </form>
          )}

          {/* --- LOGIN FORM (USERNAME + PASSWORD) --- */}
          {!isRegister && !isForgot && !isReset && (
            <form onSubmit={handleLogin}>
              <div className="form-group">
                <label className="form-label" htmlFor="login-username">Username</label>
                <input
                  id="login-username"
                  type="text"
                  className="input"
                  placeholder="Enter your username"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  required
                />
              </div>

              <div className="form-group">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <label className="form-label" htmlFor="login-password">Password</label>
                  <a style={{ fontSize: "0.82rem" }} onClick={() => navigate("/forgot-password")}>
                    Forgot password?
                  </a>
                </div>
                <div className="password-wrap">
                  <input
                    id="login-password"
                    type={showPassword ? "text" : "password"}
                    className="input"
                    placeholder="Enter your password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    required
                  />
                  <button type="button" className="password-toggle" onClick={() => setShowPassword((p) => !p)}>
                    {showPassword ? "Hide" : "Show"}
                  </button>
                </div>
              </div>

              <label className="checkbox-row">
                <input
                  type="checkbox"
                  checked={rememberMe}
                  onChange={(e) => setRememberMe(e.target.checked)}
                />
                <span>Remember me for 7 days</span>
              </label>

              <button type="submit" className="btn btn-primary btn-full" disabled={submitting}>
                {submitting ? "Signing in..." : "Sign In"}
              </button>

              <div className="auth-footer">
                Don't have an account? <a onClick={() => navigate("/register")}>Create one</a>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
  );
};

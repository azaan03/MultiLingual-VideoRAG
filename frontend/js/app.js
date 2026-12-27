// Root React App: Hash Routing, Auth State, Theme Toggle, and Sidebar Shell
(function () {
  const { useEffect, useState } = React;

  const NAV_LINKS = [
    { path: "/dashboard", label: "Dashboard", icon: "M3 12l2-2m0 0l7-7 7 7M5 10v10a1 1 0 001 1h3m10-11l2 2m-2-2v10a1 1 0 01-1 1h-3m-6 0h6" },
    { path: "/analyze", label: "New Video Analysis", icon: "M12 4v16m8-8H4" },
    { path: "/videos", label: "My Videos", icon: "M15 10l4.553-2.276A1 1 0 0121 8.618v6.764a1 1 0 01-1.447.894L15 14M5 18h8a2 2 0 002-2V8a2 2 0 00-2-2H5a2 2 0 00-2 2v8a2 2 0 002 2z" },
    { path: "/chat-history", label: "Chat History", icon: "M8 10h.01M12 10h.01M16 10h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" },
    { path: "/settings", label: "Settings", icon: "M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z" },
  ];

  function getHashPath() {
    return (window.location.hash || "#/dashboard").replace(/^#/, "") || "/dashboard";
  }

  function App() {
    const [route, setRoute] = useState(getHashPath);
    const [user, setUser] = useState(null);
    const [loading, setLoading] = useState(true);
    const [menuOpen, setMenuOpen] = useState(false);
    const [theme, setTheme] = useState(() => localStorage.getItem("voxintel_theme") || "light");

    function navigate(path) {
      window.location.hash = "#" + path;
      setRoute(path);
      setMenuOpen(false);
    }

    useEffect(() => {
      const onHashChange = () => setRoute(getHashPath());
      window.addEventListener("hashchange", onHashChange);
      return () => window.removeEventListener("hashchange", onHashChange);
    }, []);

    useEffect(() => {
      document.documentElement.setAttribute("data-theme", theme);
      localStorage.setItem("voxintel_theme", theme);
    }, [theme]);

    useEffect(() => {
      if (!window.VoxAPI.getToken()) {
        setLoading(false);
        return;
      }
      window.VoxAPI.me()
        .then(setUser)
        .catch(() => {
          window.VoxAPI.clearToken();
          setUser(null);
        })
        .finally(() => setLoading(false));
    }, []);

    useEffect(() => {
      const onExpired = () => {
        setUser(null);
        navigate("/login");
      };
      window.addEventListener("auth:expired", onExpired);
      return () => window.removeEventListener("auth:expired", onExpired);
    }, []);

    async function handleLogout() {
      try { await window.VoxAPI.logout(); } catch {}
      window.VoxAPI.clearToken();
      setUser(null);
      navigate("/login");
    }

    const toggleTheme = () => setTheme((p) => (p === "light" ? "dark" : "light"));

    if (loading) {
      return (
        <div className="auth-page">
          <div className="spinner" />
        </div>
      );
    }

    const { AuthPage, Dashboard, Analyze, Videos, VideoDetail, ChatHistory, Settings } = window.VoxPages;

    const [routePath, routeQuery = ""] = route.split("?");

    if (!user) {
      if (routePath === "/reset-password") {
        const params = new URLSearchParams(routeQuery);
        return <AuthPage mode="reset" resetToken={params.get("token") || ""} onAuth={setUser} navigate={navigate} />;
      }
      if (routePath === "/forgot-password") {
        return <AuthPage mode="forgot" onAuth={setUser} navigate={navigate} />;
      }
      return <AuthPage mode={routePath === "/register" ? "register" : "login"} onAuth={setUser} navigate={navigate} />;
    }

    const videoMatch = routePath.match(/^\/videos\/(\d+)$/);

    let pageContent;
    if (videoMatch) {
      pageContent = <VideoDetail videoId={videoMatch[1]} navigate={navigate} />;
    } else if (routePath === "/analyze") {
      pageContent = <Analyze navigate={navigate} />;
    } else if (routePath === "/videos") {
      pageContent = <Videos navigate={navigate} />;
    } else if (routePath === "/chat-history") {
      pageContent = <ChatHistory navigate={navigate} />;
    } else if (routePath === "/settings") {
      pageContent = <Settings user={user} theme={theme} toggleTheme={toggleTheme} />;
    } else {
      pageContent = <Dashboard user={user} navigate={navigate} />;
    }

    return (
      <div className="app-shell">
        <aside className={`sidebar ${menuOpen ? "open" : ""}`}>
          <div className="sidebar-top">
            <div className="brand-mark">
              <span className="brand-icon">MA</span>
              <span>Multilingual AI</span>
            </div>
          </div>

          <nav className="sidebar-nav">
            {NAV_LINKS.map((item) => (
              <button
                key={item.path}
                type="button"
                className={`nav-item ${route === item.path || (item.path === "/videos" && videoMatch) ? "active" : ""}`}
                onClick={() => navigate(item.path)}
              >
                <svg className="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
                  <path d={item.icon} />
                </svg>
                <span>{item.label}</span>
              </button>
            ))}
          </nav>

          <div className="sidebar-footer">
            <button type="button" className="nav-item" onClick={toggleTheme}>
              <svg className="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9">
                {theme === "light" ? (
                  <path d="M21 12.79A9 9 0 1111.21 3 7 7 0 0021 12.79z" />
                ) : (
                  <g><circle cx="12" cy="12" r="5"/><line x1="12" y1="1" x2="12" y2="3"/><line x1="12" y1="21" x2="12" y2="23"/><line x1="4.22" y1="4.22" x2="5.64" y2="5.64"/><line x1="18.36" y1="18.36" x2="19.78" y2="19.78"/><line x1="1" y1="12" x2="3" y2="12"/><line x1="21" y1="12" x2="23" y2="12"/></g>
                )}
              </svg>
              <span>{theme === "light" ? "Dark Mode" : "Light Mode"}</span>
            </button>
            <div className="user-pill">
              <span className="user-avatar">
                {(user.name || "U").split(" ").map((w) => w[0]).join("").slice(0, 2).toUpperCase()}
              </span>
              <div className="user-pill-info">
                <div className="user-pill-name">{user.name}</div>
                <div className="user-pill-email">@{user.username}</div>
              </div>
            </div>
            <button type="button" className="btn btn-secondary btn-sm btn-full" onClick={handleLogout}>
              Logout
            </button>
          </div>
        </aside>

        <div className="main-area">
          <header className="mobile-topbar">
            <div className="brand-mark">
              <span className="brand-icon">MA</span>
              <span>Multilingual AI</span>
            </div>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => setMenuOpen((p) => !p)}>
              {menuOpen ? "Close" : "Menu"}
            </button>
          </header>
          <main className="content-container">{pageContent}</main>
        </div>
      </div>
    );
  }

  ReactDOM.createRoot(document.getElementById("root")).render(<App />);
})();

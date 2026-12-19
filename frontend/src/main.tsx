import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Link, NavLink, Route, Routes, useLocation } from "react-router-dom";
import "./index.css";
import { api, setAccessCode, type PublicConfig } from "./api";
import { ToastProvider } from "./ui";
import NewRun from "./pages/NewRun";
import RunView from "./pages/RunView";
import Dashboard from "./pages/Dashboard";
import Landing from "./pages/Landing";

function Shell() {
  const [cfg, setCfg] = useState<PublicConfig | null>(null);
  const onLanding = useLocation().pathname === "/";
  useEffect(() => {
    // Hidden owner unlock: /?key=... stores the code locally and strips it from the address bar.
    const url = new URL(window.location.href);
    const key = url.searchParams.get("key");
    if (key) {
      setAccessCode(key);
      url.searchParams.delete("key");
      window.history.replaceState(null, "", url.pathname + url.search + url.hash);
    }
    api.config().then(setCfg).catch(() => {});
  }, []);
  const link = ({ isActive }: { isActive: boolean }) =>
    `px-3 py-1.5 rounded-md text-sm font-medium ${isActive ? "bg-slate-100 text-slate-900" : "text-slate-600 hover:text-slate-900"}`;
  return (
    <div className="min-h-screen">
      <header className="bg-white border-b border-slate-200">
        <div className="max-w-6xl mx-auto px-6 h-14 flex items-center gap-6 overflow-x-auto">
          <NavLink to="/" className="flex items-center gap-2 font-semibold text-slate-900">
            <span className="h-7 w-7 rounded-lg bg-indigo-600 grid place-items-center text-white text-sm">⌁</span>
            Hookline
          </NavLink>
          <nav className="flex gap-1">
            <NavLink to="/app" className={link}>Write a message</NavLink>
            <NavLink to="/dashboard" className={link}>History</NavLink>
          </nav>
          <div className="ml-auto flex items-center gap-3 text-xs text-slate-500 whitespace-nowrap">
            {onLanding && <Link to="/app" className="btn-primary !py-1.5">Open the app →</Link>}
            {!onLanding && cfg && !cfg.demo_mode && (
              <span className="inline-flex items-center gap-1.5 rounded-md bg-emerald-50 text-emerald-700 px-2 py-1 font-medium">
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" /> Live · {cfg.model}
              </span>
            )}
            {!onLanding && cfg?.demo_mode && (
              <span className="rounded-md bg-amber-50 text-amber-800 px-2 py-1 font-medium" title="LLM_PROVIDER=mock: built-in examples only">
                Offline mode · examples only
              </span>
            )}
            {!onLanding && <span className="hidden md:inline">Drafts only: never sends anything</span>}
          </div>
        </div>
      </header>
      {onLanding ? <Landing config={cfg} /> : (
        <main className="max-w-6xl mx-auto px-6 py-8">
          <Routes>
            <Route path="/app" element={<NewRun config={cfg} />} />
            <Route path="/runs/:id" element={<RunView />} />
            <Route path="/dashboard" element={<Dashboard />} />
            <Route path="*" element={<div className="text-center py-20 text-slate-500">Page not found. <Link className="text-indigo-600 hover:underline" to="/">Go home</Link></div>} />
          </Routes>
        </main>
      )}
    </div>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <ToastProvider>
        <Shell />
      </ToastProvider>
    </BrowserRouter>
  </StrictMode>,
);

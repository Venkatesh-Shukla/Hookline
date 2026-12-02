import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, NavLink, Route, Routes } from "react-router-dom";
import "./index.css";
import { api, type PublicConfig } from "./api";
import { ToastProvider } from "./ui";
import NewRun from "./pages/NewRun";
import RunView from "./pages/RunView";
import Dashboard from "./pages/Dashboard";
import Profiles from "./pages/Profiles";

function Shell() {
  const [cfg, setCfg] = useState<PublicConfig | null>(null);
  useEffect(() => {
    api.config().then(setCfg).catch(() => {});
  }, []);
  const link = ({ isActive }: { isActive: boolean }) =>
    `px-3 py-1.5 rounded-md text-sm font-medium ${isActive ? "bg-slate-100 text-slate-900" : "text-slate-600 hover:text-slate-900"}`;
  return (
    <div className="min-h-screen">
      <header className="bg-white border-b border-slate-200">
        <div className="max-w-6xl mx-auto px-6 h-14 flex items-center gap-6">
          <NavLink to="/" className="flex items-center gap-2 font-semibold text-slate-900">
            <span className="h-7 w-7 rounded-lg bg-indigo-600 grid place-items-center text-white text-sm">⌁</span>
            Hookline
          </NavLink>
          <nav className="flex gap-1">
            <NavLink to="/" end className={link}>New run</NavLink>
            <NavLink to="/dashboard" className={link}>Dashboard</NavLink>
            <NavLink to="/profiles" className={link}>Sender profiles</NavLink>
          </nav>
          <div className="ml-auto flex items-center gap-3 text-xs text-slate-500">
            {cfg && !cfg.demo_mode && (
              <span className="inline-flex items-center gap-1.5 rounded-md bg-emerald-50 text-emerald-700 px-2 py-1 font-medium">
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" /> Live research · {cfg.model}
              </span>
            )}
            {cfg?.demo_mode && (
              <span className="rounded-md bg-amber-50 text-amber-800 px-2 py-1 font-medium" title="LLM_PROVIDER=mock: fictional demo prospects with canned model replies">
                Demo mode · offline fixtures
              </span>
            )}
            <span>Never sends email — drafts only</span>
          </div>
        </div>
      </header>
      <main className="max-w-6xl mx-auto px-6 py-8">
        <Routes>
          <Route path="/" element={<NewRun config={cfg} />} />
          <Route path="/runs/:id" element={<RunView />} />
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/profiles" element={<Profiles />} />
        </Routes>
      </main>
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

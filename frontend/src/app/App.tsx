import { useQuery } from "@tanstack/react-query";
import {
  Bell,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Layers3,
  LogOut,
  Menu,
  Moon,
  Sun,
  X,
} from "lucide-react";
import { lazy, Suspense, useEffect, useState } from "react";
import {
  Link,
  Navigate,
  NavLink,
  Outlet,
  Route,
  Routes,
  useLocation,
} from "react-router-dom";
import { Button, Empty, Loading } from "../components/ui";
import { api, rows, scalar } from "../lib/api";
import { groups } from "./navigation";
import { useWorkspace } from "./session";

const Login = lazy(() => import("../features/Login"));
const Dashboard = lazy(() => import("../features/Dashboard"));
const Resources = lazy(() => import("../features/Resources"));
function Layout() {
  const { admin, source, setSource, logout } = useWorkspace();
  const [collapsed, setCollapsed] = useState(false);
  const [mobile, setMobile] = useState(false);
  const [inboxOpen, setInboxOpen] = useState(false);
  const [dark, setDark] = useState(
    () => localStorage.getItem("inventra.theme") === "dark",
  );
  const location = useLocation();
  const unread = useQuery({
    queryKey: ["unread", source],
    queryFn: async ({ signal }) =>
      (
        await api.get<{ count: number }>(
          "/automation/notifications/unread-count",
          { params: { source }, signal },
        )
      ).data,
    enabled: Boolean(admin),
    refetchInterval: 60_000,
  });
  const inbox = useQuery({
    queryKey: ["header-inbox", source],
    queryFn: async ({ signal }) =>
      rows(
        (
          await api.get("/automation/notifications", {
            params: { source, limit: 5 },
            signal,
          })
        ).data,
      ),
    enabled: Boolean(admin) && inboxOpen,
  });
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    localStorage.setItem("inventra.theme", dark ? "dark" : "light");
  }, [dark]);
  if (!admin) return <Navigate to="/login" replace />;
  const title =
    groups
      .flatMap((g) => g.items)
      .find((i) => location.pathname.split("/")[1] === i.path)?.title ??
    "Workspace";
  return (
    <div className={"shell " + (collapsed ? "collapsed" : "")}>
      <a href="#main-content" className="skip">
        Skip to content
      </a>
      {mobile && (
        <button
          className="mobile-overlay"
          aria-label="Close navigation"
          onClick={() => setMobile(false)}
        />
      )}
      <aside
        className={"sidebar " + (mobile ? "mobile-open" : "")}
        aria-label="Sidebar"
      >
        <Link
          className="brand"
          to="/dashboard"
          onClick={() => setMobile(false)}
        >
          <span>
            <Layers3 size={23} />
          </span>
          <b>
            Inventra<span className="brand-accent"> AI</span>
          </b>
        </Link>
        <button
          className="mobile-close"
          aria-label="Close navigation"
          onClick={() => setMobile(false)}
        >
          <X size={19} />
        </button>
        <nav aria-label="Workspace">
          {groups.map((group) => (
            <div className="nav-group" key={group.label}>
              <h2>{group.label}</h2>
              {group.items.map(({ title, path, icon: Icon }) => (
                <NavLink
                  title={title}
                  aria-label={title}
                  to={"/" + path}
                  key={path}
                  onClick={() => setMobile(false)}
                >
                  <Icon size={18} />
                  <span>{title}</span>
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
        <button
          className="sidebar-bottom"
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          onClick={() => setCollapsed(!collapsed)}
        >
          {collapsed ? <ChevronRight size={17} /> : <ChevronLeft size={17} />}
          <span>Collapse sidebar</span>
        </button>
      </aside>
      <div className="workspace">
        <header className="topbar">
          <div className="breadcrumbs">
            <Button
              className="mobile-toggle"
              kind="quiet"
              aria-label="Open navigation"
              onClick={() => setMobile(true)}
            >
              <Menu size={21} />
            </Button>
            <span>Workspace</span>
            <ChevronRight size={13} />
            <strong>{title}</strong>
          </div>
          <div className="top-actions">
            <label className="source-select">
              <i />
              <select
                aria-label="Data source"
                value={source}
                onChange={(event) =>
                  setSource(
                    event.target.value === "synthetic"
                      ? "synthetic"
                      : "operational",
                  )
                }
              >
                <option value="operational">Operational</option>
                <option value="synthetic">Synthetic</option>
              </select>
            </label>
            <Button
              kind="quiet"
              className="theme"
              aria-label={dark ? "Use light theme" : "Use dark theme"}
              onClick={() => setDark(!dark)}
            >
              {dark ? <Sun size={18} /> : <Moon size={18} />}
            </Button>
            <details
              className="profile header-inbox"
              onToggle={(event) => setInboxOpen(event.currentTarget.open)}
            >
              <summary
                className="bell button quiet"
                aria-label={
                  unread.data
                    ? "Notifications, " + unread.data.count + " unread"
                    : "Notifications"
                }
              >
                <Bell size={19} />
                {Boolean(unread.data?.count) && <i />}
              </summary>
              <div className="profile-menu inbox-menu">
                <strong>Notifications</strong>
                {inbox.isPending ? (
                  <p role="status">Loading notifications?</p>
                ) : inbox.isError ? (
                  <p role="alert">Inbox unavailable</p>
                ) : inbox.data?.length ? (
                  inbox.data.map((entry, index) => (
                    <p key={String(entry.id ?? index)}>
                      <b>{scalar(entry.severity)}</b>
                      <span>{entry.read_at ? "Read" : "Unread"}</span>
                    </p>
                  ))
                ) : (
                  <p>No notifications</p>
                )}
                <Link
                  to="/notifications"
                  onClick={(event) => {
                    const panel = event.currentTarget.closest("details");
                    if (panel) panel.open = false;
                  }}
                >
                  Open inbox
                </Link>
              </div>
            </details>
            <details className="profile">
              <summary>
                <span className="avatar">
                  {admin.full_name.slice(0, 1).toUpperCase()}
                </span>
                <span className="profile-name">
                  {admin.full_name}
                  <small>Administrator</small>
                </span>
                <ChevronDown size={14} />
              </summary>
              <div className="profile-menu">
                <Link to="/settings">Settings</Link>
                <Button kind="quiet" onClick={logout}>
                  <LogOut size={16} /> Sign out
                </Button>
              </div>
            </details>
          </div>
        </header>
        <main id="main-content" className="main">
          <Suspense fallback={<Loading />}>
            <Outlet />
          </Suspense>
        </main>
      </div>
    </div>
  );
}
export default function App() {
  return (
    <Suspense fallback={<Loading />}>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route element={<Layout />}>
          <Route index element={<Navigate to="/dashboard" replace />} />
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/*" element={<Resources />} />
        </Route>
        <Route path="*" element={<Empty title="Page not found" />} />
      </Routes>
    </Suspense>
  );
}

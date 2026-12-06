import { useQuery } from "@tanstack/react-query";
import { Link, Outlet, useLocation, useNavigate } from "react-router-dom";

import { type Tenant, api } from "../api";
import { useSignOut, useUser } from "../session";
import { Notifications } from "./Notifications";

function NavItem({ to, children }: { to: string; children: React.ReactNode }) {
  const location = useLocation();
  const [path, search = ""] = to.split("?");
  // "Queue" and "Assigned to me" share a path; the query decides which one is current.
  const mine = new URLSearchParams(location.search).get("mine") === "true";
  const current = path === "/tickets" ? location.pathname.startsWith("/tickets") && mine === search.includes("mine=true") : location.pathname.startsWith(path);
  return (
    <Link to={to} aria-current={current ? "page" : undefined}>
      {children}
    </Link>
  );
}

export function Shell() {
  const user = useUser();
  const signOut = useSignOut();
  const navigate = useNavigate();
  const { data: tenant } = useQuery({ queryKey: ["tenant"], queryFn: () => api<Tenant>("/tenant") });

  return (
    <>
      <a className="skip-link" href="#main">
        Skip to Content
      </a>
      <div className="shell">
        <header className="sidebar">
          <div className="sidebar-top">
            <Link to="/tickets" className="brand">
              <svg width="28" height="28" viewBox="0 0 32 32" aria-hidden="true">
                <path fill="currentColor" d="M4 7h24v6a3 3 0 0 0 0 6v6H4v-6a3 3 0 0 0 0-6z" />
                <path stroke="var(--surface)" strokeWidth="2" strokeDasharray="2 2" d="M12 9v14" />
              </svg>
              <span className="brand-name" translate="no">
                {tenant?.name ?? "Helpdesk"}
              </span>
            </Link>
            <Notifications />
          </div>
          <nav aria-label="Main">
            <NavItem to="/tickets">Queue</NavItem>
            <NavItem to="/tickets?mine=true">Assigned to Me</NavItem>
            <NavItem to="/team">Team</NavItem>
            {user.tenant_role === "admin" && <NavItem to="/usage">Usage</NavItem>}
            {user.role === "admin" && <NavItem to="/platform">All Companies</NavItem>}
          </nav>
          <div className="sidebar-foot">
            <p className="who">
              <span className="who-name">{user.display_name}</span>
              <span className="who-role">{user.tenant_role === "admin" ? "Administrator" : "Agent"}</span>
            </p>
            <button
              type="button"
              className="link-button"
              onClick={async () => {
                await signOut();
                navigate("/sign-in");
              }}
            >
              Sign Out
            </button>
          </div>
        </header>
        <main id="main" tabIndex={-1}>
          <Outlet />
        </main>
      </div>
    </>
  );
}

import { useQuery } from "@tanstack/react-query";
import { Link, Outlet, useLocation, useMatch, useSearchParams } from "react-router-dom";

import { api, type Page, PRIORITY_LABEL, query, STATUS_LABEL, type Ticket, type TicketPriority, type TicketStatus } from "../api";
import { StubTab } from "../components/Stub";
import { formatAgo, formatNumber } from "../format";
import { useAgents } from "../session";

const STATUSES: (TicketStatus | "")[] = ["", "open", "in_progress", "closed"];

export function TicketsLayout() {
  const location = useLocation();
  const paneOpen = useMatch("/tickets/:id") !== null;
  return (
    <div className="queue-layout" data-pane={paneOpen || undefined}>
      <TicketList />
      {paneOpen && (
        <section className="pane" aria-label="Ticket details" key={location.pathname}>
          <Outlet />
        </section>
      )}
    </div>
  );
}

function TicketList() {
  const [params, setParams] = useSearchParams();
  const location = useLocation();
  const status = (params.get("status") ?? "") as TicketStatus | "";
  const priority = (params.get("priority") ?? "") as TicketPriority | "";
  const mine = params.get("mine") === "true";
  const page = Number(params.get("page") ?? 1) || 1;

  const { data, isPending, error } = useQuery({
    queryKey: ["tickets", { status, priority, mine, page }],
    queryFn: () => api<Page<Ticket>>(`/tickets${query({ status, priority, mine: mine || undefined, page, per_page: 25 })}`),
    placeholderData: (previous) => previous,
  });
  const { data: agents } = useAgents();
  const nameOf = (id: number | null) => (id === null ? null : (agents?.data.find((a) => a.id === id)?.display_name ?? "Former agent"));

  const withParams = (changes: Record<string, string | null>) => {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries(changes)) v ? next.set(k, v) : next.delete(k);
    if (!("page" in changes)) next.delete("page");
    return `?${next.toString()}`.replace(/\?$/, "");
  };
  const filtered = Boolean(status || priority);

  return (
    <section className="queue" aria-labelledby="queue-title">
      <div className="queue-head">
        <h1 id="queue-title">{mine ? "Assigned to Me" : "Queue"}</h1>
        <Link className="button primary" to={{ pathname: "/tickets/new", search: location.search }}>
          New Ticket
        </Link>
      </div>

      <div className="filters">
        <nav className="segmented" aria-label="Filter by status">
          {STATUSES.map((s) => (
            <Link
              key={s || "all"}
              to={{ pathname: "/tickets", search: withParams({ status: s || null }) }}
              aria-current={s === status ? "page" : undefined}
              data-status={s || undefined}
            >
              {s ? STATUS_LABEL[s] : "All"}
            </Link>
          ))}
        </nav>
        <label className="inline-select">
          <span>Priority</span>
          <select value={priority} onChange={(e) => setParams(new URLSearchParams(withParams({ priority: e.target.value || null }).slice(1)))}>
            <option value="">Any</option>
            {(["high", "medium", "low"] as TicketPriority[]).map((p) => (
              <option key={p} value={p}>
                {PRIORITY_LABEL[p]}
              </option>
            ))}
          </select>
        </label>
      </div>

      {error && <p className="form-error">{error.message}</p>}
      {isPending && <p className="muted">Loading tickets…</p>}

      {data && data.total === 0 && (
        <div className="empty">
          {filtered || mine ? (
            <>
              <p>{mine ? "Nothing is assigned to you right now." : "No tickets match these filters."}</p>
              {filtered && <Link to={{ pathname: "/tickets", search: mine ? "?mine=true" : "" }}>Clear Filters</Link>}
            </>
          ) : (
            <>
              <p>No tickets yet. When a customer reports a problem, open a ticket so your team can track it.</p>
              <Link className="button primary" to="/tickets/new">
                Open the First Ticket
              </Link>
            </>
          )}
        </div>
      )}

      {data && data.total > 0 && (
        <>
          <p className="queue-count" aria-live="polite">
            {formatNumber(data.total)} {data.total === 1 ? "ticket" : "tickets"}
          </p>
          <ul className="stubs">
            {data.data.map((t) => {
              const assignee = nameOf(t.assignee_id);
              const current = location.pathname === `/tickets/${t.id}`;
              return (
                <li key={t.id}>
                  <Link className="stub" to={{ pathname: `/tickets/${t.id}`, search: location.search }} aria-current={current ? "true" : undefined}>
                    <StubTab id={t.id} status={t.status} />
                    <span className="stub-body">
                      <span className="stub-subject">{t.subject}</span>
                      <span className="stub-meta">
                        {t.priority === "high" && <span className="priority-high">High priority</span>}
                        <span>{assignee ?? "Unassigned"}</span>
                        <span>Updated {formatAgo(t.update_time)}</span>
                      </span>
                    </span>
                  </Link>
                </li>
              );
            })}
          </ul>
          {data.total_pages > 1 && (
            <nav className="pager" aria-label="Pages">
              {page > 1 ? <Link to={withParams({ page: String(page - 1) })}>Previous</Link> : <span />}
              <span className="muted">
                Page {page} of {data.total_pages}
              </span>
              {page < data.total_pages ? <Link to={withParams({ page: String(page + 1) })}>Next</Link> : <span />}
            </nav>
          )}
        </>
      )}
    </section>
  );
}

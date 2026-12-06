import { useQuery } from "@tanstack/react-query";

import { type Usage as UsageData, api } from "../api";
import { formatNumber } from "../format";

/** Open, in progress and closed as one proportional bar, with the figures beside it. */
function StatusBar({ usage }: { usage: UsageData }) {
  const parts = [
    { key: "open", label: "Open", value: usage.tickets_open },
    { key: "in_progress", label: "In progress", value: usage.tickets_in_progress },
    { key: "closed", label: "Closed", value: usage.tickets_closed },
  ];
  return (
    <figure className="status-bar">
      <div className="status-bar-track" aria-hidden="true">
        {usage.tickets_total > 0 && parts.map((p) => p.value > 0 && <span key={p.key} data-status={p.key} style={{ flexGrow: p.value }} />)}
      </div>
      <figcaption>
        <dl className="status-legend">
          {parts.map((p) => (
            <div key={p.key} data-status={p.key}>
              <dt>{p.label}</dt>
              <dd>{formatNumber(p.value)}</dd>
            </div>
          ))}
        </dl>
      </figcaption>
    </figure>
  );
}

export function Usage() {
  const { data, isPending, error } = useQuery({ queryKey: ["usage"], queryFn: () => api<UsageData>("/tenant/usage") });
  return (
    <div className="page">
      <div className="page-head">
        <h1>Usage</h1>
        <p className="muted">What your company uses. Billing is based on these figures.</p>
      </div>
      {error && <p className="form-error">{error.message}</p>}
      {isPending && <p className="muted">Loading usage…</p>}
      {data && (
        <>
          <p className="usage-lead">
            <span className="usage-figure">{formatNumber(data.tickets_last_30_days)}</span> tickets opened in the last 30 days, handled by{" "}
            <span className="usage-figure">{formatNumber(data.agents)}</span> active {data.agents === 1 ? "agent" : "agents"}.
          </p>
          <h2 className="section-title">All {formatNumber(data.tickets_total)} Tickets by Status</h2>
          <StatusBar usage={data} />
        </>
      )}
    </div>
  );
}

export function Platform() {
  const { data, isPending, error } = useQuery({ queryKey: ["platform-usage"], queryFn: () => api<UsageData[]>("/admin/usage") });
  return (
    <div className="page">
      <div className="page-head">
        <h1>All Companies</h1>
        <p className="muted">Usage of every company on the platform, for billing.</p>
      </div>
      {error && <p className="form-error">{error.message}</p>}
      {isPending && <p className="muted">Loading companies…</p>}
      {data && (
        <div className="table-wrap">
          <table className="table numeric">
            <thead>
              <tr>
                <th scope="col">Company</th>
                <th scope="col">Active agents</th>
                <th scope="col">Tickets, last 30 days</th>
                <th scope="col">Open</th>
                <th scope="col">In progress</th>
                <th scope="col">Closed</th>
                <th scope="col">All tickets</th>
              </tr>
            </thead>
            <tbody>
              {data.map((u) => (
                <tr key={u.tenant_id}>
                  <th scope="row" translate="no">
                    {u.tenant_name}
                  </th>
                  <td>{formatNumber(u.agents)}</td>
                  <td>{formatNumber(u.tickets_last_30_days)}</td>
                  <td>{formatNumber(u.tickets_open)}</td>
                  <td>{formatNumber(u.tickets_in_progress)}</td>
                  <td>{formatNumber(u.tickets_closed)}</td>
                  <td>{formatNumber(u.tickets_total)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

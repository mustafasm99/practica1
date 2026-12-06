import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useRef, useState } from "react";

import { ApiError, type User, api } from "../api";
import { Field, FormError, focusFirstError } from "../components/Field";
import { useAgents, useToast, useUser } from "../session";

export function Team() {
  const me = useUser();
  const { data, isPending, error } = useAgents();
  const isAdmin = me.tenant_role === "admin";

  return (
    <div className="page">
      <div className="page-head">
        <h1>Team</h1>
        <p className="muted">{isAdmin ? "Add the agents who work on your company's tickets, and choose who can manage the team." : "The people you can assign tickets to."}</p>
      </div>

      {error && <p className="form-error">{error.message}</p>}
      {isPending && <p className="muted">Loading team…</p>}

      {data && (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th scope="col">Name</th>
                <th scope="col">Email</th>
                <th scope="col">Role</th>
                <th scope="col">Access</th>
              </tr>
            </thead>
            <tbody>
              {data.data.map((agent) => (
                <AgentRow key={agent.id} agent={agent} editable={isAdmin && agent.id !== me.id} isMe={agent.id === me.id} />
              ))}
            </tbody>
          </table>
        </div>
      )}

      {isAdmin && <AddAgent />}
    </div>
  );
}

function AgentRow({ agent, editable, isMe }: { agent: User; editable: boolean; isMe: boolean }) {
  const client = useQueryClient();
  const toast = useToast();
  const [confirming, setConfirming] = useState(false);
  const edit = useMutation({
    mutationFn: (changes: Partial<Pick<User, "tenant_role" | "is_active">>) => api<User>(`/tenant/agents/${agent.id}`, { method: "PATCH", body: changes }),
    onSuccess: (updated, changes) => {
      client.invalidateQueries({ queryKey: ["agents"] });
      setConfirming(false);
      if ("is_active" in changes) toast(updated.is_active ? `Restored access for ${updated.display_name}` : `Removed access for ${updated.display_name}`);
      else toast(`${updated.display_name} is now ${updated.tenant_role === "admin" ? "an administrator" : "an agent"}`);
    },
  });

  return (
    <tr data-inactive={!agent.is_active || undefined}>
      <td className="cell-strong">
        {agent.display_name}
        {isMe && <span className="muted"> (you)</span>}
      </td>
      <td className="cell-break" translate="no">
        {agent.email}
      </td>
      <td>
        {editable ? (
          <select
            aria-label={`Role of ${agent.display_name}`}
            value={agent.tenant_role}
            disabled={edit.isPending}
            onChange={(e) => edit.mutate({ tenant_role: e.target.value as User["tenant_role"] })}
          >
            <option value="agent">Agent</option>
            <option value="admin">Administrator</option>
          </select>
        ) : agent.tenant_role === "admin" ? (
          "Administrator"
        ) : (
          "Agent"
        )}
      </td>
      <td>
        {!editable ? (
          agent.is_active ? (
            "Active"
          ) : (
            "Removed"
          )
        ) : !agent.is_active ? (
          <button type="button" className="link-button" disabled={edit.isPending} onClick={() => edit.mutate({ is_active: true })}>
            Restore Access
          </button>
        ) : confirming ? (
          <span className="confirm-inline">
            <button type="button" className="button danger small" disabled={edit.isPending} onClick={() => edit.mutate({ is_active: false })}>
              Remove Access
            </button>
            <button type="button" className="link-button" onClick={() => setConfirming(false)}>
              Cancel
            </button>
          </span>
        ) : (
          <button type="button" className="link-button danger-text" onClick={() => setConfirming(true)}>
            Remove Access…
          </button>
        )}
        {edit.error && <p className="field-error">{edit.error.message}</p>}
      </td>
    </tr>
  );
}

function AddAgent() {
  const client = useQueryClient();
  const toast = useToast();
  const form = useRef<HTMLFormElement>(null);
  const add = useMutation({
    mutationFn: (body: object) => api<User>("/tenant/agents", { method: "POST", body }),
    onSuccess: (agent) => {
      client.invalidateQueries({ queryKey: ["agents"] });
      form.current?.reset();
      toast(`Added ${agent.display_name}. Share their password with them privately.`);
    },
    onError: () => focusFirstError(form.current),
  });
  const error = add.error instanceof ApiError ? add.error : null;

  const onSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    add.mutate(Object.fromEntries(new FormData(event.currentTarget)));
  };

  return (
    <section className="add-agent" aria-labelledby="add-agent-title">
      <h2 id="add-agent-title">Add an Agent</h2>
      <form ref={form} onSubmit={onSubmit} className="add-agent-form" noValidate>
        <Field label="Name" name="display_name" required maxLength={200} autoComplete="off" error={error?.fields.display_name} />
        <Field label="Email" name="email" type="email" required spellCheck={false} autoComplete="off" placeholder="agent@company.com…" error={error?.fields.email} />
        <Field
          label="First password"
          name="password"
          type="password"
          required
          minLength={10}
          autoComplete="new-password"
          hint="At least 10 characters. They can change it after signing in."
          error={error?.fields.password}
        />
        <label className="stacked-select">
          <span>Role</span>
          <select name="tenant_role" defaultValue="agent">
            <option value="agent">Agent</option>
            <option value="admin">Administrator</option>
          </select>
        </label>
        <FormError message={error && !Object.keys(error.fields).length ? error.message : undefined} />
        <div className="form-actions">
          <button type="submit" className="button primary" disabled={add.isPending}>
            {add.isPending ? "Adding…" : "Add Agent"}
          </button>
        </div>
      </form>
    </section>
  );
}

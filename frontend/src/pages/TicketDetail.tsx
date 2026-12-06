import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";

import { ApiError, api, PRIORITY_LABEL, STATUS_LABEL, type Ticket, type TicketPriority, type TicketStatus } from "../api";
import { Field, FormError, focusFirstError } from "../components/Field";
import { StubTab } from "../components/Stub";
import { formatDateTime } from "../format";
import { useAgents, useToast } from "../session";

function useCloseLink() {
  const location = useLocation();
  return { pathname: "/tickets", search: location.search };
}

function CloseLink() {
  return (
    <Link className="icon-button pane-close" to={useCloseLink()} aria-label="Close ticket">
      <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
        <path stroke="currentColor" strokeWidth="2" strokeLinecap="round" d="M6 6l12 12M18 6L6 18" />
      </svg>
    </Link>
  );
}

export function TicketDetail() {
  const id = Number(useParams().id);
  const { data: ticket, error, isPending } = useQuery({ queryKey: ["ticket", id], queryFn: () => api<Ticket>(`/tickets/${id}`), retry: false });

  if (isPending) return <p className="muted pane-pad">Loading ticket…</p>;
  if (error) {
    const missing = error instanceof ApiError && error.status === 404;
    return (
      <div className="pane-pad">
        <CloseLink />
        <h2>{missing ? "Ticket Not Found" : "Couldn't Load This Ticket"}</h2>
        <p className="muted">{missing ? "It may have been deleted, or it belongs to another company." : error.message}</p>
      </div>
    );
  }
  return <TicketEditor ticket={ticket} />;
}

function TicketEditor({ ticket }: { ticket: Ticket }) {
  const client = useQueryClient();
  const toast = useToast();
  const navigate = useNavigate();
  const closeTo = useCloseLink();
  const { data: agents } = useAgents();
  const nameOf = (id: number | null) => (id === null ? "Nobody" : (agents?.data.find((a) => a.id === id)?.display_name ?? "A former agent"));

  const [dirty, setDirty] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const form = useRef<HTMLFormElement>(null);
  const keepButton = useRef<HTMLButtonElement>(null);

  // Opening the delete confirmation puts focus on the safe choice.
  useEffect(() => {
    if (confirmDelete) keepButton.current?.focus();
  }, [confirmDelete]);

  const save = useMutation({
    mutationFn: (changes: Partial<Pick<Ticket, "subject" | "description" | "status" | "priority" | "assignee_id">>) =>
      api<Ticket>(`/tickets/${ticket.id}`, { method: "PATCH", body: changes }),
    onSuccess: (updated) => {
      client.setQueryData(["ticket", ticket.id], updated);
      client.invalidateQueries({ queryKey: ["tickets"] });
    },
  });
  const remove = useMutation({
    mutationFn: () => api(`/tickets/${ticket.id}`, { method: "DELETE" }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["tickets"] });
      toast(`Deleted ticket #${ticket.id}`);
      navigate(closeTo);
    },
  });

  // Warn before leaving the page with an unsaved subject or description.
  useEffect(() => {
    if (!dirty) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  const onSave = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    save.mutate(
      { subject: String(data.get("subject")), description: String(data.get("description")) },
      {
        onSuccess: () => {
          setDirty(false);
          toast("Changes saved");
        },
        onError: () => focusFirstError(form.current),
      },
    );
  };

  const saveError = save.error instanceof ApiError ? save.error : null;

  return (
    <article className="ticket">
      <div className="ticket-head">
        <StubTab id={ticket.id} status={ticket.status} />
        <CloseLink />
      </div>

      <div className="pane-pad">
        <h2 className="visually-hidden">{ticket.subject}</h2>
        <fieldset className="status-choice">
          <legend>Status</legend>
          {(["open", "in_progress", "closed"] as TicketStatus[]).map((s) => (
            <label key={s} data-status={s}>
              <input type="radio" name="status" value={s} checked={ticket.status === s} disabled={save.isPending} onChange={() => save.mutate({ status: s })} />
              <span>{STATUS_LABEL[s]}</span>
            </label>
          ))}
        </fieldset>

        <div className="ticket-selects">
          <label className="stacked-select">
            <span>Priority</span>
            <select value={ticket.priority} disabled={save.isPending} onChange={(e) => save.mutate({ priority: e.target.value as TicketPriority })}>
              {(["low", "medium", "high"] as TicketPriority[]).map((p) => (
                <option key={p} value={p}>
                  {PRIORITY_LABEL[p]}
                </option>
              ))}
            </select>
          </label>
          <label className="stacked-select">
            <span>Assignee</span>
            <select
              value={ticket.assignee_id ?? ""}
              disabled={save.isPending}
              onChange={(e) =>
                save.mutate(
                  { assignee_id: e.target.value ? Number(e.target.value) : null },
                  { onSuccess: (t) => toast(t.assignee_id ? `Assigned to ${nameOf(t.assignee_id)}` : "Ticket unassigned") },
                )
              }
            >
              <option value="">Unassigned</option>
              {agents?.data
                .filter((a) => a.is_active || a.id === ticket.assignee_id)
                .map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.display_name}
                  </option>
                ))}
            </select>
          </label>
        </div>

        <form ref={form} className="ticket-form" onSubmit={onSave} onChange={() => setDirty(true)} noValidate>
          <Field label="Subject" name="subject" defaultValue={ticket.subject} required maxLength={200} autoComplete="off" error={saveError?.fields.subject} />
          <Field
            label="Description"
            name="description"
            multiline
            rows={8}
            defaultValue={ticket.description}
            maxLength={5000}
            autoComplete="off"
            error={saveError?.fields.description}
          />
          <FormError message={saveError && !Object.keys(saveError.fields).length ? saveError.message : undefined} />
          <div className="form-actions">
            <button type="submit" className="button primary" disabled={save.isPending}>
              {save.isPending ? "Saving…" : "Save Changes"}
            </button>
            {dirty && <span className="muted">Unsaved changes</span>}
          </div>
        </form>

        <dl className="facts">
          <dt>Opened by</dt>
          <dd>{nameOf(ticket.created_by_id)}</dd>
          <dt>Opened</dt>
          <dd>{formatDateTime(ticket.create_time)}</dd>
          <dt>Last updated</dt>
          <dd>{formatDateTime(ticket.update_time)}</dd>
        </dl>

        <div className="danger-zone">
          {confirmDelete ? (
            <fieldset className="confirm">
              <legend>Delete ticket #{ticket.id}? This can't be undone.</legend>
              <button type="button" className="button danger" disabled={remove.isPending} onClick={() => remove.mutate()}>
                {remove.isPending ? "Deleting…" : "Delete Ticket"}
              </button>
              <button type="button" className="button" ref={keepButton} onClick={() => setConfirmDelete(false)}>
                Keep It
              </button>
            </fieldset>
          ) : (
            <button type="button" className="link-button danger-text" onClick={() => setConfirmDelete(true)}>
              Delete Ticket…
            </button>
          )}
          {remove.error && <p className="form-error">{remove.error.message}</p>}
        </div>
      </div>
    </article>
  );
}

export function NewTicket() {
  const client = useQueryClient();
  const toast = useToast();
  const navigate = useNavigate();
  const location = useLocation();
  const { data: agents } = useAgents();
  const form = useRef<HTMLFormElement>(null);

  const create = useMutation({
    mutationFn: (body: object) => api<Ticket>("/tickets", { method: "POST", body }),
    onSuccess: (t) => {
      client.invalidateQueries({ queryKey: ["tickets"] });
      toast(`Opened ticket #${t.id}`);
      navigate({ pathname: `/tickets/${t.id}`, search: location.search });
    },
    onError: () => focusFirstError(form.current),
  });
  const error = create.error instanceof ApiError ? create.error : null;

  const onSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const assignee = String(data.get("assignee_id") ?? "");
    create.mutate({ subject: data.get("subject"), description: data.get("description"), priority: data.get("priority"), assignee_id: assignee ? Number(assignee) : null });
  };

  return (
    <article className="ticket">
      <div className="ticket-head">
        <h2 className="new-title">New Ticket</h2>
        <CloseLink />
      </div>
      <form ref={form} className="pane-pad ticket-form" onSubmit={onSubmit} noValidate>
        <Field
          label="Subject"
          name="subject"
          required
          maxLength={200}
          autoComplete="off"
          placeholder="Printer on floor 2 won't print…"
          error={error?.fields.subject}
          autoFocus={window.matchMedia("(pointer: fine)").matches}
        />
        <Field
          label="Description"
          name="description"
          multiline
          rows={7}
          maxLength={5000}
          autoComplete="off"
          placeholder="What happened, who reported it, what you've tried…"
          error={error?.fields.description}
        />
        <fieldset className="priority-choice">
          <legend>Priority</legend>
          {(["low", "medium", "high"] as TicketPriority[]).map((p) => (
            <label key={p}>
              <input type="radio" name="priority" value={p} defaultChecked={p === "medium"} />
              <span>{PRIORITY_LABEL[p]}</span>
            </label>
          ))}
        </fieldset>
        <label className="stacked-select">
          <span>Assignee</span>
          <select name="assignee_id" defaultValue="">
            <option value="">Leave unassigned</option>
            {agents?.data
              .filter((a) => a.is_active)
              .map((a) => (
                <option key={a.id} value={a.id}>
                  {a.display_name}
                </option>
              ))}
          </select>
        </label>
        <FormError message={error && !Object.keys(error.fields).length ? error.message : undefined} />
        <div className="form-actions">
          <button type="submit" className="button primary" disabled={create.isPending}>
            {create.isPending ? "Opening…" : "Open Ticket"}
          </button>
        </div>
      </form>
    </article>
  );
}

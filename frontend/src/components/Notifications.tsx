import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

import { type Notification, type Page, api } from "../api";
import { formatAgo } from "../format";

export function Notifications() {
  const [open, setOpen] = useState(false);
  const panelId = useId();
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const navigate = useNavigate();
  const client = useQueryClient();

  const { data } = useQuery({
    queryKey: ["notifications"],
    queryFn: () => api<Page<Notification>>("/notifications?per_page=15"),
    refetchInterval: 30_000,
  });
  const unread = data?.data.filter((n) => !n.read_at).length ?? 0;

  const markRead = useMutation({
    mutationFn: (id: number) => api(`/notifications/${id}/read`, { method: "POST" }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["notifications"] }),
  });
  const markAll = useMutation({
    mutationFn: () => api("/notifications/read-all", { method: "POST" }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["notifications"] }),
  });

  useEffect(() => {
    if (!open) return;
    const onPointer = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setOpen(false);
        button.current?.focus();
      }
    };
    document.addEventListener("pointerdown", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const openTicket = (note: Notification) => {
    if (!note.read_at) markRead.mutate(note.id);
    setOpen(false);
    if (note.ticket_id) navigate(`/tickets/${note.ticket_id}`);
  };

  return (
    <div className="notifications" ref={root}>
      <button
        ref={button}
        type="button"
        className="icon-button"
        aria-expanded={open}
        aria-controls={panelId}
        aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"}
        onClick={() => setOpen((v) => !v)}
      >
        <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true">
          <path fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" d="M6 16V11a6 6 0 1 1 12 0v5l1.5 2h-15zM10 20.5a2 2 0 0 0 4 0" />
        </svg>
        {unread > 0 && (
          <span className="badge" aria-hidden="true">
            {unread}
          </span>
        )}
      </button>

      <div className="notifications-panel" id={panelId} hidden={!open}>
        <div className="notifications-head">
          <h2>Notifications</h2>
          {unread > 0 && (
            <button type="button" className="link-button" onClick={() => markAll.mutate()}>
              Mark All Read
            </button>
          )}
        </div>
        {data?.data.length ? (
          <ul>
            {data.data.map((note) => (
              <li key={note.id}>
                <button type="button" className="notification" data-unread={!note.read_at || undefined} onClick={() => openTicket(note)}>
                  <span className="notification-message">
                    {!note.read_at && <span className="visually-hidden">Unread: </span>}
                    {note.message}
                  </span>
                  <span className="notification-time">{formatAgo(note.create_time)}</span>
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted notifications-empty">You'll be told here when a colleague assigns you a ticket.</p>
        )}
      </div>
    </div>
  );
}

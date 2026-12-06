import { STATUS_LABEL, type TicketStatus } from "../api";

/** The perforated tab of a ticket stub: its number, coloured by status. */
export function StubTab({ id, status }: { id: number; status: TicketStatus }) {
  return (
    <span className="stub-tab" data-status={status}>
      <span className="stub-number">
        <span className="visually-hidden">Ticket </span>
        <span aria-hidden="true">#</span>
        {id}
      </span>
      <span className="stub-status">{STATUS_LABEL[status]}</span>
    </span>
  );
}

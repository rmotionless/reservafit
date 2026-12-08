const STATUS_LABEL = { confirmed: "Reservada", waitlist: "En lista de espera" };

export default function SessionCard({ session, busy, onBook, onCancel, compact = false }) {
  const start = new Date(session.starts_at);
  const hour = start.toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit", timeZone: "Europe/Madrid" });
  const mine = session.my_booking;
  const full = session.free_spots === 0;
  const taken = session.capacity - session.free_spots;
  const pct = Math.round((100 * taken) / session.capacity);

  return (
    <article className={`session ${mine ? `is-${mine.status}` : ""} ${compact ? "compact" : ""}`}>
      <div className="session-top">
        <span className="session-time">{hour}</span>
        {mine && <span className={`badge ${mine.status}`}>{STATUS_LABEL[mine.status]}</span>}
      </div>
      <h4>{session.class_name}</h4>
      <p className="muted small">{session.trainer_name} · {session.duration_minutes} min</p>
      <div className={`meter ${full ? "full" : ""}`} aria-hidden="true"><span style={{ width: `${pct}%` }} /></div>
      <p className={`spots ${full ? "full" : ""}`}>
        {full ? "Completa" : `${session.free_spots} de ${session.capacity} plazas libres`}
      </p>
      {mine ? (
        <button className="ghost" disabled={busy} onClick={() => onCancel(mine.id)}>Cancelar reserva</button>
      ) : (
        <button className="primary" disabled={busy} onClick={() => onBook(session.id)}>
          {busy ? "Reservando…" : full ? "Unirme a la lista de espera" : "Reservar"}
        </button>
      )}
    </article>
  );
}

const STATUS_LABEL = { confirmed: "Reservada", waitlist: "En lista de espera" };

export default function SessionCard({ session, busy, onBook, onCancel }) {
  const start = new Date(session.starts_at);
  const hour = start.toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit", timeZone: "Europe/Madrid" });
  const mine = session.my_booking;
  const full = session.free_spots === 0;

  return (
    <article className={`session ${mine ? `is-${mine.status}` : ""}`}>
      <div className="session-time">{hour}</div>
      <h3>{session.class_name}</h3>
      <p className="muted">{session.trainer_name} · {session.duration_minutes} min</p>
      <p className={`spots ${full ? "full" : ""}`}>
        {full ? "Completa" : `${session.free_spots} de ${session.capacity} plazas libres`}
      </p>
      {mine ? (
        <>
          <span className={`badge ${mine.status}`}>{STATUS_LABEL[mine.status]}</span>
          <button disabled={busy} onClick={() => onCancel(mine.id)}>Cancelar</button>
        </>
      ) : (
        <button className="primary" disabled={busy} onClick={() => onBook(session.id)}>
          {full ? "Apuntarme a la lista de espera" : "Reservar"}
        </button>
      )}
    </article>
  );
}

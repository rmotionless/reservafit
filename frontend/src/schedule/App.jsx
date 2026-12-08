import { useCallback, useEffect, useMemo, useState } from "react";
import { bookSession, cancelBooking, getSessions } from "../shared/api";
import Coach from "./Coach";
import SessionCard from "./SessionCard";

const TZ = "Europe/Madrid";
const dayKey = (iso) => new Date(iso).toLocaleDateString("sv-SE", { timeZone: TZ }); // YYYY-MM-DD local

export default function App({ name }) {
  const [sessions, setSessions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState(null);
  const [notice, setNotice] = useState(null);
  const [filter, setFilter] = useState("Todas");

  const load = useCallback(async () => {
    try {
      setSessions(await getSessions());
    } catch (e) {
      setNotice({ type: "error", text: e.message });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  // Acción común para reservar/cancelar: bloquea la tarjeta, muestra el resultado y recarga plazas.
  const act = useCallback(async (id, fn, okText) => {
    setBusyId(id);
    setNotice(null);
    try {
      const res = await fn();
      setNotice({ type: "ok", text: res.status === "waitlist" ? "Clase completa: te hemos apuntado a la lista de espera." : okText });
      await load();
      return res;
    } catch (e) {
      setNotice({ type: "error", text: e.message });
      return null;
    } finally {
      setBusyId(null);
    }
  }, [load]);

  const book = useCallback((id) => act(id, () => bookSession(id), "¡Reserva confirmada!"), [act]);
  const cancel = useCallback((sid, bid) => act(sid, () => cancelBooking(bid), "Reserva cancelada."), [act]);

  const classNames = useMemo(() => ["Todas", ...new Set(sessions.map((s) => s.class_name))], [sessions]);
  const byDay = useMemo(() => {
    const groups = {};
    sessions
      .filter((s) => filter === "Todas" || s.class_name === filter)
      .forEach((s) => (groups[dayKey(s.starts_at)] ??= []).push(s));
    return Object.entries(groups);
  }, [sessions, filter]);
  const mine = sessions.filter((s) => s.my_booking);
  const next = mine.find((s) => s.my_booking.status === "confirmed");

  return (
    <div className="schedule">
      <header className="hero">
        <div>
          <p className="eyebrow">Próximos 7 días</p>
          <h1>Hola, {name}</h1>
          <p className="lede">
            {loading ? "Cargando tu semana…" : mine.length
              ? <>Tienes <b>{mine.length}</b> clase{mine.length > 1 ? "s" : ""} esta semana{next && <> · la próxima es <b>{next.class_name}</b> el {fmtDay(next.starts_at)}</>}.</>
              : "Aún no tienes clases esta semana. Pide ideas al coach o elige en el horario."}
          </p>
        </div>
      </header>

      <Coach onBook={book} busyId={busyId} />

      {notice && <div className={`notice ${notice.type}`} role="status">{notice.text}</div>}

      <div className="schedule-head">
        <h2>Horario</h2>
        <div className="filters" role="group" aria-label="Filtrar por clase">
          {classNames.map((c) => (
            <button key={c} className={c === filter ? "chip active" : "chip"} aria-pressed={c === filter} onClick={() => setFilter(c)}>{c}</button>
          ))}
        </div>
      </div>

      {loading && <div className="days">{[0, 1, 2].map((i) => <div key={i} className="skeleton" />)}</div>}
      {!loading && byDay.length === 0 && <p className="muted">No hay sesiones programadas para estos días.</p>}
      <div className="days">
        {byDay.map(([day, list]) => (
          <section key={day} className="day">
            <h3 className="day-title">{fmtDayHeader(day)}</h3>
            {list.map((s) => (
              <SessionCard key={s.id} session={s} busy={busyId === s.id} onBook={book} onCancel={(bid) => cancel(s.id, bid)} />
            ))}
          </section>
        ))}
      </div>
    </div>
  );
}

const fmtDay = (iso) => new Date(iso).toLocaleString("es-ES", { weekday: "long", hour: "2-digit", minute: "2-digit", timeZone: TZ });
const fmtDayHeader = (day) => new Date(day + "T12:00").toLocaleDateString("es-ES", { weekday: "long", day: "numeric", month: "short" });

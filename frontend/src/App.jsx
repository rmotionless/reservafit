import { useCallback, useEffect, useMemo, useState } from "react";
import { bookSession, cancelBooking, getSessions } from "./api";
import SessionCard from "./SessionCard";

const dayKey = (iso) => new Date(iso).toLocaleDateString("sv-SE", { timeZone: "Europe/Madrid" }); // YYYY-MM-DD local

export default function App() {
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

  const act = async (id, fn, okText) => {
    setBusyId(id);
    setNotice(null);
    try {
      const res = await fn();
      setNotice({ type: "ok", text: res.status === "waitlist" ? "Clase completa: te hemos apuntado a la lista de espera." : okText });
      await load(); // refresca plazas libres desde el backend
    } catch (e) {
      setNotice({ type: "error", text: e.message });
    } finally {
      setBusyId(null);
    }
  };

  const classNames = useMemo(() => ["Todas", ...new Set(sessions.map((s) => s.class_name))], [sessions]);
  const byDay = useMemo(() => {
    const groups = {};
    sessions
      .filter((s) => filter === "Todas" || s.class_name === filter)
      .forEach((s) => (groups[dayKey(s.starts_at)] ??= []).push(s));
    return Object.entries(groups);
  }, [sessions, filter]);

  if (loading) return <p className="muted">Cargando horario…</p>;

  return (
    <div className="schedule">
      <div className="schedule-head">
        <h1>Horario de la semana</h1>
        <div className="filters" role="group" aria-label="Filtrar por clase">
          {classNames.map((c) => (
            <button key={c} className={c === filter ? "chip active" : "chip"} onClick={() => setFilter(c)}>{c}</button>
          ))}
        </div>
      </div>
      {notice && <div className={`notice ${notice.type}`} role="status">{notice.text}</div>}
      {byDay.length === 0 && <p className="muted">No hay sesiones programadas para estos días.</p>}
      <div className="days">
        {byDay.map(([day, list]) => (
          <section key={day} className="day">
            <h2>{new Date(day + "T12:00").toLocaleDateString("es-ES", { weekday: "long", day: "numeric", month: "short" })}</h2>
            {list.map((s) => (
              <SessionCard
                key={s.id}
                session={s}
                busy={busyId === s.id}
                onBook={(id) => act(s.id, () => bookSession(id), "¡Reserva confirmada!")}
                onCancel={(bid) => act(s.id, () => cancelBooking(bid), "Reserva cancelada.")}
              />
            ))}
          </section>
        ))}
      </div>
    </div>
  );
}

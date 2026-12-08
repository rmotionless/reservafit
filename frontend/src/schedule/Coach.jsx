import { useState } from "react";
import { askCoach } from "../shared/api";

const IDEAS = ["Ganar flexibilidad", "Quemar calorías", "Cuidar la espalda", "Coger fuerza", "Solo puedo por las tardes"];
const TZ = "Europe/Madrid";
const when = (iso) => new Date(iso).toLocaleString("es-ES", { weekday: "short", day: "numeric", hour: "2-digit", minute: "2-digit", timeZone: TZ });

export default function Coach({ onBook, busyId }) {
  const [goal, setGoal] = useState("");
  const [state, setState] = useState({ status: "idle" });
  const [booked, setBooked] = useState({});

  const ask = async (e) => {
    e?.preventDefault();
    setState({ status: "loading" });
    try {
      setState({ status: "done", data: await askCoach(goal) });
      setBooked({});
    } catch (err) {
      setState({ status: "error", error: err.message });
    }
  };

  const book = async (id) => {
    const res = await onBook(id);
    if (res) setBooked((b) => ({ ...b, [id]: res.status }));
  };

  const data = state.data;
  return (
    <section className="coach" aria-labelledby="coach-title">
      <div className="coach-intro">
        <span className="coach-icon" aria-hidden="true">✦</span>
        <div>
          <h2 id="coach-title">Coach IA</h2>
          <p className="muted">Cuéntale qué buscas y te propone clases de esta semana con plazas libres.</p>
        </div>
      </div>
      <form className="coach-form" onSubmit={ask}>
        <label className="sr-only" htmlFor="coach-goal">Tu objetivo</label>
        <textarea
          id="coach-goal" rows={2} maxLength={300} value={goal} onChange={(e) => setGoal(e.target.value)}
          placeholder="Ej.: quiero ganar flexibilidad y solo puedo por las tardes"
        />
        <div className="coach-actions">
          <div className="ideas">
            {IDEAS.map((i) => (
              <button type="button" key={i} className="chip" onClick={() => setGoal((g) => (g ? `${g}, ${i.toLowerCase()}` : i))}>{i}</button>
            ))}
          </div>
          <button className="primary" disabled={state.status === "loading"}>
            {state.status === "loading" ? "Pensando…" : "Recomiéndame clases"}
          </button>
        </div>
      </form>

      {state.status === "error" && <div className="notice error" role="alert">{state.error}</div>}
      {state.status === "loading" && <div className="coach-results"><div className="skeleton" /><div className="skeleton" /><div className="skeleton" /></div>}
      {state.status === "done" && (
        <div aria-live="polite">
          <p className="coach-summary">
            {data.summary}{" "}
            <span className={`badge ${data.source === "ai" ? "ai" : ""}`}>{data.source === "ai" ? "Generado con Claude" : "Recomendación automática"}</span>
          </p>
          <div className="coach-results">
            {data.picks.map(({ session: s, reason }) => {
              const status = booked[s.id];
              return (
                <article key={s.id} className="pick">
                  <p className="pick-when">{when(s.starts_at)}</p>
                  <h3>{s.class_name}</h3>
                  <p className="pick-reason">{reason}</p>
                  {status ? (
                    <span className={`badge ${status}`}>{status === "waitlist" ? "En lista de espera" : "Reservada ✓"}</span>
                  ) : (
                    <button className="primary" disabled={busyId === s.id} onClick={() => book(s.id)}>
                      {s.free_spots ? "Reservar" : "Lista de espera"}
                    </button>
                  )}
                </article>
              );
            })}
          </div>
        </div>
      )}
    </section>
  );
}

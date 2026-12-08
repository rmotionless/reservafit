import { useEffect, useState } from "react";
import { getStats } from "../shared/api";
import { BarList, DailyChart, HourChart } from "./charts";

const TZ = "Europe/Madrid";
const fmtDate = (iso, opts) => new Date(iso).toLocaleString("es-ES", { timeZone: TZ, ...opts });

export default function Dashboard() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    getStats().then(setData).catch((e) => setError(e.message));
  }, []);

  if (error) return <div className="notice error" role="alert">{error}</div>;
  if (!data) return <div className="grid kpis">{[...Array(4)].map((_, i) => <div key={i} className="skeleton tile" />)}</div>;

  const k = data.kpis;
  return (
    <div className="dashboard">
      <div className="page-head">
        <div>
          <p className="eyebrow">Panel de gerencia</p>
          <h1>Cómo va el gimnasio</h1>
          <p className="lede" style={{ margin: 0 }}>
            Del {fmtDate(data.window.from + "T12:00", { day: "numeric", month: "short" })} al {fmtDate(data.window.to + "T12:00", { day: "numeric", month: "short" })}: últimos 30 días y la semana que viene.
          </p>
        </div>
        <a className="btn" href="/admin/gym/session/add/">+ Nueva sesión</a>
      </div>

      <div className="grid kpis">
        <Kpi label="Ocupación media" value={`${k.occupancy}%`} hint={`${k.sessions} sesiones en el periodo`} meter={k.occupancy} />
        <Kpi label="Asistencia real" value={`${k.attendance}%`} hint="de las reservas confirmadas ya celebradas" meter={k.attendance} />
        <Kpi label="Reservas próximas" value={k.upcoming_bookings} hint={`${k.waitlist} en lista de espera`} />
        <Kpi label="Socios activos" value={`${k.active_members}/${k.total_members}`} hint={`${k.cancellation_rate}% de cancelaciones`} />
      </div>

      {data.insights.length > 0 && (
        <section className="panel insights" aria-labelledby="insights-title">
          <h2 id="insights-title">Qué haría esta semana</h2>
          <ul>{data.insights.map((t) => <li key={t}>{t}</li>)}</ul>
        </section>
      )}

      <section className="panel" aria-labelledby="daily-title">
        <div className="panel-head">
          <h2 id="daily-title">Reservas por día</h2>
          <div className="legend"><span className="key key-a" />Reservas confirmadas <span className="key key-b" />Aforo</div>
        </div>
        <DailyChart rows={data.daily} />
      </section>

      <div className="grid two">
        <section className="panel" aria-labelledby="class-title">
          <h2 id="class-title">Ocupación por clase</h2>
          <BarList rows={data.by_class.map((c) => ({ label: c.name, value: c.occupancy, note: `${c.sessions} sesiones · ${c.attendance}% asistencia` }))} />
        </section>
        <section className="panel" aria-labelledby="hour-title">
          <h2 id="hour-title">Horas punta</h2>
          <HourChart rows={data.by_hour} />
        </section>
      </div>

      <div className="grid two">
        <section className="panel" aria-labelledby="trainer-title">
          <h2 id="trainer-title">Entrenadores</h2>
          <table className="table">
            <thead><tr><th>Nombre</th><th>Sesiones</th><th>Ocupación</th></tr></thead>
            <tbody>
              {data.trainers.map((t) => (
                <tr key={t.name}><td>{t.name}</td><td>{t.sessions}</td><td>{t.occupancy}%</td></tr>
              ))}
            </tbody>
          </table>
        </section>
        <section className="panel" aria-labelledby="hot-title">
          <h2 id="hot-title">Clases con lista de espera</h2>
          {data.hot_sessions.length === 0 ? (
            <p className="muted">Ninguna clase próxima tiene lista de espera.</p>
          ) : (
            <ul className="hot">
              {data.hot_sessions.map((s) => (
                <li key={s.id}>
                  <div>
                    <strong>{s.class_name}</strong>
                    <span className="muted"> · {fmtDate(s.starts_at, { weekday: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })}</span>
                  </div>
                  <span className="badge waitlist">{s.waitlist} esperando</span>
                  <a href={`/admin/gym/session/${s.id}/change/`}>Ampliar aforo</a>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}

function Kpi({ label, value, hint, meter }) {
  return (
    <div className="tile">
      <p className="tile-label">{label}</p>
      <p className="tile-value">{value}</p>
      {meter !== undefined && <div className="meter"><span style={{ width: `${Math.min(meter, 100)}%` }} /></div>}
      <p className="tile-hint">{hint}</p>
    </div>
  );
}

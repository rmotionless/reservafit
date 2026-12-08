// Gráficos en SVG/HTML sin librerías externas: menos peso y control total del estilo.
import { useState } from "react";

const TZ = "Europe/Madrid";

export function BarList({ rows }) {
  if (!rows.length) return <p className="muted">Sin datos.</p>;
  return (
    <ul className="barlist">
      {rows.map((r) => (
        <li key={r.label}>
          <div className="barlist-row">
            <span>{r.label}</span>
            <strong>{r.value}%</strong>
          </div>
          <div className="meter"><span style={{ width: `${Math.min(r.value, 100)}%` }} /></div>
          {r.note && <p className="barlist-note">{r.note}</p>}
        </li>
      ))}
    </ul>
  );
}

export function HourChart({ rows }) {
  if (!rows.length) return <p className="muted">Sin datos.</p>;
  const peak = Math.max(...rows.map((r) => r.occupancy));
  return (
    <div className="hours" role="img" aria-label={rows.map((r) => `${r.hour}, ${r.occupancy}%`).join("; ")}>
      {rows.map((r) => (
        <div key={r.hour} className="hour">
          <span className="hour-value">{r.occupancy}%</span>
          <div className="hour-track">
            <div className={`hour-bar ${r.occupancy === peak ? "peak" : ""}`} style={{ height: `${Math.max(r.occupancy, 2)}%` }} />
          </div>
          <span className="hour-label">{r.hour}</span>
        </div>
      ))}
    </div>
  );
}

export function DailyChart({ rows }) {
  const [hover, setHover] = useState(null);
  if (!rows.length) return <p className="muted">Sin datos.</p>;
  const W = 760, H = 220, P = { t: 12, r: 8, b: 26, l: 30 };
  const max = Math.max(...rows.map((r) => r.capacity), 1);
  const step = (W - P.l - P.r) / rows.length;
  const bw = Math.min(22, step * 0.6);
  const y = (v) => P.t + (H - P.t - P.b) * (1 - v / max);
  const today = new Date().toLocaleDateString("sv-SE", { timeZone: TZ });
  const ticks = [0, Math.round(max / 2), max];

  return (
    <div className="daily">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Reservas confirmadas frente al aforo, por día">
        {ticks.map((t) => (
          <g key={t}>
            <line x1={P.l} x2={W - P.r} y1={y(t)} y2={y(t)} className="grid-line" />
            <text x={P.l - 6} y={y(t) + 4} className="axis" textAnchor="end">{t}</text>
          </g>
        ))}
        {rows.map((r, i) => {
          const cx = P.l + step * i + step / 2;
          const isToday = r.date === today;
          const label = new Date(r.date + "T12:00").toLocaleDateString("es-ES", { day: "numeric" });
          return (
            <g key={r.date} onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)} onFocus={() => setHover(i)} onBlur={() => setHover(null)} tabIndex={0}>
              <rect x={cx - step / 2} y={P.t} width={step} height={H - P.t - P.b} fill="transparent" />
              <rect x={cx - bw / 2} y={y(r.capacity)} width={bw} height={y(0) - y(r.capacity)} rx="4" className="bar-cap" />
              <rect x={cx - bw / 2} y={y(r.confirmed)} width={bw} height={Math.max(y(0) - y(r.confirmed), 0)} rx="4" className={`bar-conf ${r.date > today ? "future" : ""}`} />
              {(i % 2 === 0 || isToday) && <text x={cx} y={H - 8} className={`axis ${isToday ? "today" : ""}`} textAnchor="middle">{isToday ? "hoy" : label}</text>}
            </g>
          );
        })}
      </svg>
      {hover !== null && (
        <div className="tooltip" style={{ left: `${((P.l + step * hover + step / 2) / W) * 100}%` }}>
          <strong>{new Date(rows[hover].date + "T12:00").toLocaleDateString("es-ES", { weekday: "short", day: "numeric", month: "short" })}</strong>
          <span>{rows[hover].confirmed} de {rows[hover].capacity} plazas</span>
        </div>
      )}
    </div>
  );
}

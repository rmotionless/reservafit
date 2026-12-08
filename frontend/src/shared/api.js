// Cliente mínimo para la API de Django (autenticación por sesión + CSRF).
const csrf = () => document.querySelector("[name=csrfmiddlewaretoken]")?.value ?? "";

async function request(path, options = {}) {
  const res = await fetch(`/api/${path}`, {
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", "X-CSRFToken": csrf(), ...(options.headers || {}) },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `Error ${res.status}`);
  return data;
}

export const getSessions = (from) => request(`sessions/${from ? `?from=${from}` : ""}`);
export const bookSession = (sessionId) => request("bookings/", { method: "POST", body: JSON.stringify({ session_id: sessionId }) });
export const cancelBooking = (bookingId) => request(`bookings/${bookingId}/cancel/`, { method: "POST" });
export const getStats = () => request("stats/");
export const askCoach = (goal) => request("coach/", { method: "POST", body: JSON.stringify({ goal }) });

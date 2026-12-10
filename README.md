# ReservaFit

Aplicación web para gestionar las reservas de clases de un centro deportivo pequeño. Proyecto Fin de Máster del Máster en Desarrollo Web Full Stack (Conquer Blocks).

**Demo en producción:** https://reservafit-wofa.onrender.com (usuarios de prueba más abajo; la primera carga puede tardar un minuto porque el plan gratuito suspende el servicio sin uso).

- **Backend:** Django 5.2 + Django REST Framework, PostgreSQL en producción (SQLite en local).
- **Frontend:** plantillas de Django para el área del entrenador y dos vistas **React 18 (Vite)** que consumen la API REST: el horario del socio con el coach IA y el panel de gerencia con gráficos.
- **IA:** el *coach* recomienda clases con **Claude** (SDK oficial de Anthropic, salida estructurada validada con Pydantic). Sin `ANTHROPIC_API_KEY`, un recomendador por reglas da la respuesta, así que la demo funciona siempre.

## Funcionalidades destacadas

- **Reservas sin sobreventa:** la plaza se asigna dentro de una transacción con bloqueo de fila (`select_for_update`), así que el aforo se respeta aunque dos socios reserven a la vez. Si la clase está llena, el socio entra en lista de espera y sube solo cuando alguien cancela.
- **Coach IA para el socio:** el socio escribe su objetivo ("ganar flexibilidad, solo por las tardes") y recibe hasta 3 clases de la próxima semana con el motivo de cada una, y las reserva con un clic. El backend envía a Claude el historial del socio y las sesiones candidatas, valida que los ids devueltos existan, limita el uso (20 consultas/hora por socio) y guarda en caché las respuestas 15 minutos.
- **Panel de gerencia:** ocupación media, asistencia real, reservas próximas, socios activos, reservas por día, ocupación por clase y por franja horaria, rendimiento por entrenador, clases con lista de espera y recomendaciones automáticas ("abre una sesión extra de Spinning el jueves").
- **Diseño propio:** tema oscuro, adaptado a móvil y accesible (foco visible, `aria-live` en los resultados, sin desbordes horizontales a 390 px).

## Roles

| Rol | Qué puede hacer |
|---|---|
| Gerencia (administrador) | Panel con métricas y recomendaciones (React, `/gerencia/`), alta de sesiones con un formulario validado (`/gerencia/sesiones/nueva/`: fecha futura, aforo de 1 a 60, sin solapes del entrenador y repetición semanal) y gestión de usuarios, clases y sesiones en `/admin/`. |
| Entrenador | Ve sus sesiones, la lista de asistentes y marca la asistencia (`/entrenador/`). |
| Socio | Consulta el horario, pide recomendaciones al coach IA, reserva o cancela plaza (React, `/horario/`) y ve su historial (`/mis-reservas/`). |

## Usuarios de prueba

Los crea `python manage.py seed_demo`. Contraseña de todos: valor de `DEMO_PASSWORD` (por defecto `ReservaFit2026!`).

| Usuario | Rol |
|---|---|
| `admin` | Administrador |
| `entrenador1`, `entrenador2` | Entrenador |
| `socio1`, `socio2`, `socio3` | Socio |

El comando también crea 21 socios más (sin contraseña utilizable) y cuatro semanas de historial, para que las estadísticas tengan volumen. `socio1` no tiene reservas la semana en curso, así que es el mejor para probar el coach.

## Instalación en local

Requisitos: Python 3.12+ y Node 20+.

```bash
git clone <url-del-repositorio> reservafit && cd reservafit
python -m venv .venv && source .venv/bin/activate   # en Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Abre http://127.0.0.1:8000 y entra con cualquiera de los usuarios de prueba.

### Frontend React

El build ya compilado está en `static/app/` (`schedule.js` para el horario, `dashboard.js` para el panel). Para modificarlo:

```bash
cd frontend
npm install
npm run dev      # servidor de desarrollo con proxy a Django en :8000
npm run build    # vuelve a generar static/app/
```

## API REST

Autenticación por sesión de Django; las peticiones de escritura llevan la cabecera `X-CSRFToken`.

| Método | Ruta | Descripción | Permiso |
|---|---|---|---|
| GET | `/api/sessions/?from=YYYY-MM-DD` | Sesiones de los próximos 7 días con plazas libres y mi reserva | Autenticado |
| GET | `/api/bookings/` | Mis reservas | Socio |
| POST | `/api/bookings/` | Reservar `{ "session_id": 1 }` (confirmada o lista de espera) | Socio |
| POST | `/api/bookings/<id>/cancel/` | Cancelar; promociona al primero de la lista de espera | Socio (propia) |
| POST | `/api/coach/` | Recomendaciones `{ "goal": "texto libre" }` → `{ source: "ai" \| "rules", summary, picks[] }` | Socio (20/hora) |
| GET | `/api/stats/` | Métricas del panel de gerencia (30 días atrás, 7 adelante) | Gerencia |

## Tests

```bash
python manage.py test gym
```

27 tests. Cubren la lógica de aforo y lista de espera, el formulario de alta de sesiones (fecha, aforo, solapes del entrenador, repeticiones y permisos), los permisos por rol en la API, el panel del entrenador, las métricas de gerencia y el coach: modo por reglas, modo IA con el cliente simulado (ids inventados descartados, rechazo o error → reglas) y una prueba con el SDK real sobre un transporte HTTP simulado que comprueba la petición que se enviaría a la API. Ningún test llama a la API real.

## Despliegue

La aplicación se puede desplegar de dos formas. Ninguna necesita secretos en el repositorio.

**Render (recomendado, con PostgreSQL):** en Render, *New → Blueprint* y elegir este repositorio. `render.yaml` crea el servicio web y la base de datos PostgreSQL, genera `SECRET_KEY` y enlaza `DATABASE_URL`. `build.sh` instala dependencias, recoge estáticos, migra y carga los datos de ejemplo; el servidor es `gunicorn config.wsgi`. El dominio `*.onrender.com` se añade solo a `ALLOWED_HOSTS` y `CSRF_TRUSTED_ORIGINS`.

**Vercel:** importar el repositorio en Vercel (preset Django) y definir `SECRET_KEY`. `pyproject.toml` compila la vista React durante el build. Con `DATABASE_URL` (por ejemplo, Neon desde el Marketplace de Vercel) los datos son persistentes; sin ella se usa una base SQLite de demostración que se recrea con los datos de ejemplo al arrancar cada instancia.

Variables de entorno: `SECRET_KEY`, `DEBUG` (False en producción), `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `DATABASE_URL`, `DEMO_PASSWORD` (opcional), `ANTHROPIC_API_KEY` (opcional, activa el coach con Claude; en Render se añade en *Environment*) y `ANTHROPIC_MODEL` (opcional, por defecto `claude-opus-5-5`).

Las llamadas a Claude activan el *fallback* del servidor (`fallbacks: "default"`): si el modelo declina una petición, la API la reintenta con el modelo que Anthropic recomienda para ese caso.

## Estructura

```
config/        Configuración de Django (settings, urls)
gym/           App principal: modelos, lógica de reservas, API, vistas, tests y comando seed_demo
  forms.py     Formulario validado de alta de sesiones (gerencia)
  coach.py     Coach IA (Claude + recomendador por reglas)
  stats.py     Métricas del panel de gerencia
templates/     Plantillas HTML
static/        CSS y build de React
frontend/      Código fuente React (Vite): src/schedule (horario + coach) y src/dashboard (panel)
```

# ReservaFit

Aplicación web para gestionar las reservas de clases de un centro deportivo pequeño. Proyecto Fin de Máster del Máster en Desarrollo Web Full Stack (Conquer Blocks).

**Demo en producción:** https://reservafit-wofa.onrender.com (usuarios de prueba más abajo; la primera carga puede tardar un minuto porque el plan gratuito suspende el servicio sin uso).

- **Backend:** Django 5.2 + Django REST Framework, PostgreSQL en producción (SQLite en local).
- **Frontend:** plantillas de Django para el área del entrenador y del administrador, y una vista **React 18 (Vite)** para el horario semanal del socio, que consume la API REST del backend.

## Roles

| Rol | Qué puede hacer |
|---|---|
| Administrador | Gestiona usuarios, tipos de clase, sesiones y reservas desde `/admin/`. |
| Entrenador | Ve sus sesiones, la lista de asistentes y marca la asistencia (`/entrenador/`). |
| Socio | Consulta el horario, reserva o cancela plaza (React, `/horario/`) y ve su historial (`/mis-reservas/`). |

## Usuarios de prueba

Los crea `python manage.py seed_demo`. Contraseña de todos: valor de `DEMO_PASSWORD` (por defecto `ReservaFit2026!`).

| Usuario | Rol |
|---|---|
| `admin` | Administrador |
| `entrenador1`, `entrenador2` | Entrenador |
| `socio1`, `socio2`, `socio3` | Socio |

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

El build ya compilado está en `static/schedule/`. Para modificarlo:

```bash
cd frontend
npm install
npm run dev      # servidor de desarrollo con proxy a Django en :8000
npm run build    # vuelve a generar static/schedule/
```

## API REST

Autenticación por sesión de Django; las peticiones de escritura llevan la cabecera `X-CSRFToken`.

| Método | Ruta | Descripción | Permiso |
|---|---|---|---|
| GET | `/api/sessions/?from=YYYY-MM-DD` | Sesiones de los próximos 7 días con plazas libres y mi reserva | Autenticado |
| GET | `/api/bookings/` | Mis reservas | Socio |
| POST | `/api/bookings/` | Reservar `{ "session_id": 1 }` (confirmada o lista de espera) | Socio |
| POST | `/api/bookings/<id>/cancel/` | Cancelar; promociona al primero de la lista de espera | Socio (propia) |

## Tests

```bash
python manage.py test gym
```

Cubren la lógica de aforo y lista de espera, los permisos por rol en la API y el panel del entrenador.

## Despliegue

La aplicación se puede desplegar de dos formas. Ninguna necesita secretos en el repositorio.

**Render (recomendado, con PostgreSQL):** en Render, *New → Blueprint* y elegir este repositorio. `render.yaml` crea el servicio web y la base de datos PostgreSQL, genera `SECRET_KEY` y enlaza `DATABASE_URL`. `build.sh` instala dependencias, recoge estáticos, migra y carga los datos de ejemplo; el servidor es `gunicorn config.wsgi`. El dominio `*.onrender.com` se añade solo a `ALLOWED_HOSTS` y `CSRF_TRUSTED_ORIGINS`.

**Vercel:** importar el repositorio en Vercel (preset Django) y definir `SECRET_KEY`. `pyproject.toml` compila la vista React durante el build. Con `DATABASE_URL` (por ejemplo, Neon desde el Marketplace de Vercel) los datos son persistentes; sin ella se usa una base SQLite de demostración que se recrea con los datos de ejemplo al arrancar cada instancia.

Variables de entorno: `SECRET_KEY`, `DEBUG` (False en producción), `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `DATABASE_URL`, `DEMO_PASSWORD` (opcional).

## Estructura

```
config/        Configuración de Django (settings, urls)
gym/           App principal: modelos, lógica de reservas, API, vistas, tests y comando seed_demo
templates/     Plantillas HTML
static/        CSS y build de React
frontend/      Código fuente React (Vite)
```

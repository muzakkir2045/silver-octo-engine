
# LinkPulse API

An asynchronous URL shortener and click analytics backend built with **FastAPI**, **SQLAlchemy (`asyncio`)**, **Alembic**, **Pydantic**, and **PostgreSQL** (`asyncpg`), featuring JWT bearer authentication, configurable sliding-window rate limiting, background expiration updates, status transition validation, asynchronous click logging via `BackgroundTasks`, and click analytics.

## Features

* **User Authentication & Account Management:** Register users, issue JWT access tokens via OAuth2 password flow, fetch the current user profile, update username/email, and delete accounts.
* **URL Shortening & Lifecycle Management:** Create short links (subject to a configurable sliding-window rate limit per user) with optional custom aliases, per-user `long_url` deduplication, list a user's links, partially update alias or status with state transition checks, and delete links.
* **Collision-Safe Short ID Generation:** Generates fixed 8-character Base62 IDs from SHA-256 digests (`creator_key::long_url::salt`), retrying up to a configurable limit (`MAX_RETRIES_CREATE`) with a random salt on `IntegrityError` and returning an existing link if a concurrent insert wins the race.
* **Link Expiration & Background Cleanup:** Runs a scheduled job every 5 minutes to mark expired links as `Expired`, combined with a runtime expiration check on redirects so expired links are caught immediately.
* **Sliding-Window Rate Limiting:** Throttles redirect requests per client IP and link creation requests per authenticated user ID using a 60-second sliding window and configurable limits, returning `429 Too Many Requests` with the remaining wait time in seconds.
* **Optimized Shortcode & Alias Redirection:** Looks up a matching `shortcode` or `custom_alias` in a single query, checks expiration and `"Active"` status, schedules click recording via FastAPI `BackgroundTasks`, and returns a `302 Found` redirect to `long_url`.
* **Click Tracking & Analytics:** Records click events (`timestamp`, client `ip`, `user-agent`, `link_id`, `user_id`) in the background and returns total clicks, unique clicks (by IP), and a daily breakdown (`Day`, `Total Clicks`, `Unique Clicks`).

## Tech Stack

* **Framework:** FastAPI
* **Database, ORM & Migrations:** PostgreSQL via `asyncpg`, SQLAlchemy 2.0 async (`AsyncSession`, `DeclarativeBase`), and Alembic
* **Validation & Settings:** Pydantic (`EmailStr`, `SecretStr`, `Enum`) and `pydantic-settings`
* **Auth & Security:** PyJWT (`jwt`), OAuth2 (`OAuth2PasswordBearer` / `OAuth2PasswordRequestForm`), and `pwdlib`

## Project Structure

```text
.
├── .env
├── .gitignore
├── alembic/             # Alembic migration scripts and environment config
├── alembic.ini          # Alembic configuration file
├── auth.py              # Password hashing, JWT creation/verification, current user dependency
├── config.py            # Environment settings loaded from .env
├── database.py          # Async PostgreSQL engine, session factory, get_db dependency
├── main.py              # FastAPI app, lifespan table creation & job startup, router mounting, redirect & background click logging
├── models.py            # SQLAlchemy models: User, Links, Clicks
├── README.md
├── requirements.txt
├── schemas.py           # Pydantic request/response schemas and status_state enum
├── utils.py             # Fixed-length Base62 encoder, SHA-256 short ID generator, and status transition check
├── routers/
│   ├── __init__.py
│   ├── urls.py          # URL CRUD, creation rate limiting, retry logic, state check, and click analytics
│   └── users.py         # User registration, login token, profile, and account endpoints
└── services/
    ├── __init__.py
    └── jobs.py          # Scheduled 5-minute job for updating expired links
```

## Configuration

Create a `.env` file in the project root:

```env
SECRET_KEY=secret_key
DATABASE_URL=postgresql+asyncpg://username:password@localhost:5433/db_name
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
URL="http://127.0.0.1:8000/"
RATE_LIMIT_READ_URL_REQUESTS=100
RATE_LIMIT_CREATE_URL_REQUESTS=20
MAX_RETRIES_CREATE=5
```

* `SECRET_KEY` is required (`SecretStr` in `config.py`).
* `DATABASE_URL` configures the async PostgreSQL connection string (`postgresql+asyncpg://...`) used by `create_async_engine` in `database.py`.
* `ALGORITHM` defaults to `"HS256"`.
* `ACCESS_TOKEN_EXPIRE_MINUTES` defaults to `30`.
* `URL` sets the base URL used for shortcodes.
* `RATE_LIMIT_READ_URL_REQUESTS` sets the per-IP request cap within the 60-second redirect rate-limit window (default: `100`).
* `RATE_LIMIT_CREATE_URL_REQUESTS` sets the per-user request cap within the 60-second link creation rate-limit window (default: `20`).
* `MAX_RETRIES_CREATE` sets the maximum number of shortcode generation retry attempts on `IntegrityError` (default: `5`).

## Running Locally

Install dependencies, run migrations if needed, and start the server:

```bash
pip install -r requirements.txt
alembic upgrade head
uvicorn main:app --reload
```

The app runs at `http://127.0.0.1:8000` by default (interactive API docs are available at `/docs`).

## API Endpoints

### Root & Redirects (`main.py`)

* `GET /` — Health check returning `{"Message": "Ok"}`.
* `GET /{shortcode}` — Applies per-IP sliding-window rate limiting, fetches the link in a single query by `shortcode` or `custom_alias`, checks expiration and `"Active"` status, queues click logging via `BackgroundTasks`, and returns a `302 Found` redirect to `long_url`.

### Users (`/api/users`)

* `POST /api/users/register` — Register a new user (`username`, `email`, `password`).
* `POST /api/users/token` — Authenticate with form `username` (user email) and `password` to receive a JWT `access_token`.
* `GET /api/users/me` — Return the authenticated user's profile (requires Bearer token).
* `PATCH /api/users/update` — Update the authenticated user's `username` and/or `email` (requires Bearer token).
* `DELETE /api/users/delete` — Delete the authenticated user's account (requires Bearer token).

### URLs & Analytics (`/api/urls`)

All `/api/urls` routes require a valid Bearer token:

* `GET /api/urls/all` — List links belonging to the current user.
* `POST /api/urls/create` — Enforces the per-user sliding-window creation rate limit, normalizes URLs without `https://` by prepending `https://`, returns an existing link if already created by the current user for that `long_url`, checks custom alias availability, and creates a new link with an 8-character Base62 shortcode (retrying up to `MAX_RETRIES_CREATE` times with a random salt on `IntegrityError`).
* `PATCH /api/urls/update/{id}/partial` — Partially update `custom_alias` and/or `status` (`Active`, `Disabled`, `Expired`) for a link by `id`, enforcing allowed status transitions via the state machine.
* `DELETE /api/urls/delete/{id}` — Delete a link owned by the current user (`204 No Content`).
* `GET /api/urls/stats/{id}` — Return click analytics for link `id` owned by the current user:
  * `"Total Clicks"`: count of recorded click IP entries
  * `"Unique Clicks"`: distinct IP count
  * `"data"`: list of daily rows with `"Day"`, `"Total Clicks"`, and `"Unique Clicks"` grouped by date

## Design Decisions

* **Single-Query Redirect Lookup & Background Click Logging:** Consolidated redirect link lookup into a single query and moved click recording into FastAPI `BackgroundTasks` so redirect responses (`302 Found`) return without waiting on click insertion.
* **Deterministic 8-Char Base62 IDs + Collision Retries:** Hashes `creator_key::long_url::salt` with SHA-256 and encodes it into a fixed 8-character Base62 string (`0-9A-Za-z`). On `IntegrityError`, the transaction rolls back, checks for a concurrent duplicate for the same user and URL, and retries with a random salt(random text string) up to `MAX_RETRIES_CREATE` attempts.
* **Status Transition State Machine:** Allows switching between `Active` and `Disabled`, while blocking transitions away from `Expired` with `406 Not Acceptable`.
* **5-Minute Expiration Job + Runtime Redirect Check:** Runs the expiration cleanup job every 5 minutes instead of every second to avoid continuous database queries and unnecessary overhead, while still keeping stored link statuses updated. Checking expiration at redirect time catches expired links immediately between runs and handles cases where multiple requests arrive within the same second.
* **HTTP `302 Found` Instead of `301 Moved Permanently`:** Uses `302` temporary redirects so clients and browsers continue hitting the server for subsequent visits rather than permanently caching the destination URL. This keeps click analytics accurate and keeps link status/lifecycle behavior straightforward.
* **PostgreSQL + Alembic Migrations:** Migrated from SQLite to PostgreSQL (`asyncpg`) with `DATABASE_URL` driven by settings and schema changes tracked via Alembic.
* **OAuth2 & Modern Password Hashing (`pwdlib`):** Uses FastAPI's OAuth2 password flow with JWT tokens for stateless authentication and `pwdlib` for modern password hashing and verification.
* **Configurable Sliding-Window Rate Limiting:** Evaluates timestamps within a rolling 60-second window per IP (for redirects) and per user ID (for URL creation) using environment-configured thresholds, returning `429 Too Many Requests` along with the calculated retry delay in seconds when the window cap is reached.
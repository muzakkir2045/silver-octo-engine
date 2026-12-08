
# LinkPulse API

An asynchronous URL shortener and click analytics backend built with **FastAPI**, **SQLAlchemy (`asyncio`)**, **Pydantic**, and **SQLite** (`aiosqlite`), with JWT bearer authentication, sliding-window rate limiting, and click/status tracking.

## Features

* **User Authentication & Account Management:** Register users, issue JWT access tokens via OAuth2 password flow, fetch the current user profile, update username/email, and delete accounts.
* **URL Shortening & Lifecycle Management:** Create short links with optional custom aliases and controlled status states (`Active`, `Disabled`, `Expired`), list a user's links, partially update alias or status, and delete links.
* **Sliding-Window Rate Limiting:** Throttles redirect requests per client IP and link creation requests per authenticated user ID using a 60-second sliding window, returning `429 Too Many Requests` with the remaining wait time in seconds.
* **Shortcode & Alias Redirection:** Redirects requests matching either a generated shortcode URL or a custom alias (`302 Found`) when the link status is `"Active"`.
* **Click Tracking & Analytics:** Records click events (`timestamp`, client `ip`, `user-agent`, `link_id`, `user_id`) and returns total clicks, unique clicks (by IP), and a daily breakdown (`Day`, `Total Clicks`, `Unique Clicks`).

## Tech Stack

* **Framework:** FastAPI
* **Database & ORM:** SQLite via `aiosqlite` and SQLAlchemy 2.0 async (`AsyncSession`, `DeclarativeBase`)
* **Validation & Settings:** Pydantic (`EmailStr`, `SecretStr`, `Enum`) and `pydantic-settings`
* **Auth & Security:** PyJWT (`jwt`), OAuth2 (`OAuth2PasswordBearer` / `OAuth2PasswordRequestForm`), and `pwdlib`

## Project Structure

```text
.
├── .gitignore
├── auth.py          # Password hashing, JWT creation/verification, current user dependency
├── config.py        # Environment settings loaded from .env
├── database.py      # Async SQLite engine (linkpulse.db), session factory, get_db dependency
├── main.py          # FastAPI app, lifespan table creation, router mounting, redirect & click logging
├── models.py        # SQLAlchemy models: User, Links, Clicks
├── schemas.py       # Pydantic request/response schemas and status_state enum
├── utils.py         # SHA-256 + Base62 short ID generator
└── routers/
    ├── urls.py      # URL CRUD, creation rate limiting, and click analytics endpoints
    └── users.py     # User registration, login token, profile, and account endpoints
```

## Configuration

Create a `.env` file in the project root:

```env
SECRET_KEY=secret_key
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
URL="[http://127.0.0.1:8000/](http://127.0.0.1:8000/)"
```

* `SECRET_KEY` is required (`SecretStr` in `config.py`).
* `ALGORITHM` defaults to `"HS256"`.
* `ACCESS_TOKEN_EXPIRE_MINUTES` defaults to `30`.
* `URL` sets the base URL used for shortcodes.
* The SQLite database file is configured as `sqlite+aiosqlite:///./linkpulse.db` in `database.py`, and tables are created automatically on startup via `Base.metadata.create_all`.

## Running Locally

Install dependencies (FastAPI, Uvicorn, SQLAlchemy, `aiosqlite`, `pydantic[email]`, `pydantic-settings`, PyJWT, `pwdlib`), then start the server:

```bash
uvicorn main:app --reload
```

The app runs at `http://127.0.0.1:8000` by default (interactive API docs are available at `/docs`).

## API Endpoints

### Root & Redirects (`main.py`)

* `GET /` — Health check returning `{"Message": "Ok"}`.
* `GET /{shortcode}` — Applies per-IP sliding-window rate limiting, looks up a matching `shortcode` or `custom_alias`, and if `status == "Active"`, logs a click and returns a `302 Found` redirect to `long_url`.

### Users (`/api/users`)

* `POST /api/users/register` — Register a new user (`username`, `email`, `password`).
* `POST /api/users/token` — Authenticate with form `username` (user email) and `password` to receive a JWT `access_token`.
* `GET /api/users/me` — Return the authenticated user's profile (requires Bearer token).
* `PATCH /api/users/update` — Update the authenticated user's `username` and/or `email` (requires Bearer token).
* `DELETE /api/users/delete` — Delete the authenticated user's account (requires Bearer token).

### URLs & Analytics (`/api/urls`)

All `/api/urls` routes require a valid Bearer token:

* `GET /api/urls/all` — List links belonging to the current user.
* `POST /api/urls/create` — Applies per-user sliding-window rate limiting and creates a short link (`long_url`, optional `custom_alias`, `status` using `status_state`: `"Active"`, `"Disabled"`, or `"Expired"`). Normalizes URLs without `https://` by prepending `https://`, and returns an existing link if `long_url` already exists.
* `PATCH /api/urls/update/{id}/partial` — Partially update `custom_alias` and/or `status` (`Active`, `Disabled`, `Expired`) for a link by `id`.
* `DELETE /api/urls/delete/{id}` — Delete a link owned by the current user (`204 No Content`).
* `GET /api/urls/stats/{id}` — Return click analytics for link `id` owned by the current user:
  * `"Total Clicks"`: count of recorded click IP entries
  * `"Unique Clicks"`: distinct IP count
  * `"data"`: list of daily rows with `"Day"`, `"Total Clicks"`, and `"Unique Clicks"` grouped by date

## Design Decisions

* **HTTP `302 Found` Instead of `301 Moved Permanently`:** Uses `302` temporary redirects so clients and browsers continue hitting the server for subsequent visits rather than permanently caching the destination URL. This keeps click analytics accurate and keeps link status/lifecycle behavior straightforward.
* **OAuth2 & Modern Password Hashing (`pwdlib`):** Uses FastAPI's OAuth2 password flow with JWT tokens for stateless authentication and `pwdlib` for modern password hashing and verification.
* **Sliding-Window Rate Limiting:** Evaluates timestamps within a rolling 60-second window per IP (for redirects) and per user ID (for URL creation), returning `429 Too Many Requests` along with the calculated retry delay in seconds when the window cap is reached.
* **Restricted Link Status Enum (`status_state`):** Constrains link status to `"Active"`, `"Disabled"`, and `"Expired"` so invalid status strings are rejected early and link availability is explicit.
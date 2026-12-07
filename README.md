
# LinkPulse API

An asynchronous URL shortener and click analytics backend built with **FastAPI**, **SQLAlchemy (`asyncio`)**, **Pydantic**, and **SQLite** (`aiosqlite`), with JWT bearer authentication.

## Features

* **User Authentication & Account Management:** Register users, issue JWT access tokens via OAuth2 password flow, fetch the current user profile, update username/email, and delete accounts.
* **URL Shortening & Management:** Create short links with optional custom aliases and link status (`Active` / non-active), list a user's links, partially update alias or status, and delete links.
* **Shortcode & Alias Redirection:** Redirects requests matching either a generated shortcode URL or a custom alias (`302 Found`) when the link status is `"Active"`.
* **Click Tracking & Analytics:** Records click events (`timestamp`, client `ip`, `user-agent`, `link_id`, `user_id`) and returns total clicks, unique clicks (by IP), and a daily breakdown (`Day`, `Total Clicks`, `Unique Clicks`).

## Tech Stack

* **Framework:** FastAPI
* **Database & ORM:** SQLite via `aiosqlite` and SQLAlchemy 2.0 async (`AsyncSession`, `DeclarativeBase`)
* **Validation & Settings:** Pydantic (`EmailStr`, `SecretStr`) and `pydantic-settings`
* **Auth & Security:** PyJWT (`jwt`), `pwdlib`, FastAPI `OAuth2PasswordBearer` / `OAuth2PasswordRequestForm`

## Project Structure

```text
.
├── .gitignore
├── auth.py          # Password hashing, JWT creation/verification, current user dependency
├── config.py        # Environment settings loaded from .env
├── database.py      # Async SQLite engine (linkpulse.db), session factory, get_db dependency
├── main.py          # FastAPI app, lifespan table creation, router mounting, redirect & click logging
├── models.py        # SQLAlchemy models: User, Links, Clicks
├── schemas.py       # Pydantic request/response schemas
├── utils.py         # SHA-256 + Base62 short ID generator
└── routers/
    ├── urls.py      # URL CRUD and click analytics endpoints
    └── users.py     # User registration, login token, profile, and account endpoints
```

## Configuration

Create a `.env` file in the project root with your secret key (and optional token settings):

```env
SECRET_KEY=your-secret-key
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
URL="http://127.0.0.1:8000/"
```

* `SECRET_KEY` is required (`SecretStr` in `config.py`).
* `ALGORITHM` defaults to `"HS256"`.
* `ACCESS_TOKEN_EXPIRE_MINUTES` defaults to `30`.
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
* `GET /{shortcode}` — Looks up a matching `shortcode` (`http://127.0.0.1:8000/<shortcode>`) or `custom_alias`. If `status == "Active"`, logs a click and returns a `302 Found` redirect to `long_url`.

### Users (`/api/users`)

* `POST /api/users/register` — Register a new user (`username`, `email`, `password`).
* `POST /api/users/token` — Authenticate with form `username` (user email) and `password` to receive a JWT `access_token`.
* `GET /api/users/me` — Return the authenticated user's profile (requires Bearer token).
* `PATCH /api/users/update` — Update the authenticated user's `username` and/or `email` (requires Bearer token).
* `DELETE /api/users/delete` — Delete the authenticated user's account (requires Bearer token).

### URLs & Analytics (`/api/urls`)

All `/api/urls` routes require a valid Bearer token:

* `GET /api/urls/all` — List links belonging to the current user.
* `POST /api/urls/create` — Create a short link (`long_url`, optional `custom_alias`, `status` defaulting to `"Active"`). Normalizes URLs without `https://` by prepending `https://`, and returns an existing link if `long_url` already exists.
* `PATCH /api/urls/update/{id}/partial` — Partially update `custom_alias` and/or `status` for a link by `id`.
* `DELETE /api/urls/delete/{id}` — Delete a link owned by the current user (`204 No Content`).
* `GET /api/urls/stats/{id}` — Return click analytics for link `id` owned by the current user:
  * `"Total Clicks"`: count of recorded click IP entries
  * `"Unique Clicks"`: distinct IP count
  * `"data"`: list of daily rows with `"Day"`, `"Total Clicks"`, and `"Unique Clicks"` grouped by date
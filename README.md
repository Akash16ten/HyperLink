# HyperLink

[![CI](https://github.com/Akash16ten/HyperLink/actions/workflows/ci.yml/badge.svg)](https://github.com/Akash16ten/HyperLink/actions/workflows/ci.yml)

A URL shortener backend with click analytics, built with FastAPI, MongoDB and Redis.

- **Short links** with random or custom codes, and an optional expiry date
- **Analytics** per link: clicks by day, unique visitors, referrers, devices and browsers
- **Redis caching**, so repeat redirects do not touch MongoDB
- **Rate limiting** per client, using an atomic sliding window
- **Abuse protection** against unsafe destinations, code guessing and link hijacking

## Quick start

You need Docker with Compose.

```bash
git clone https://github.com/Akash16ten/HyperLink.git
cd HyperLink
cp .env.example .env
echo "SECRET_KEY=$(openssl rand -hex 32)" >> .env
docker compose up --build
```

Interactive API docs are then at <http://localhost:8000/docs>.

## API

| Method | Path | Purpose | Manage token |
| --- | --- | --- | --- |
| `POST` | `/api/v1/links` | Create a short link | |
| `GET` | `/{code}` | Redirect to the original URL | |
| `GET` | `/api/v1/links/{code}` | View a link | Required |
| `DELETE` | `/api/v1/links/{code}` | Disable a link | Required |
| `GET` | `/api/v1/links/{code}/analytics?days=30` | View click analytics | Required |
| `GET` | `/health`, `/health/ready` | Liveness and readiness | |

Create a link. `alias` and `expires_at` are optional.

```bash
curl http://localhost:8000/api/v1/links \
  -H "Content-Type: application/json" \
  -d '{"url": "https://example.com/a/very/long/path", "alias": "my-link"}'
```

```json
{
  "code": "my-link",
  "short_url": "http://localhost:8000/my-link",
  "url": "https://example.com/a/very/long/path",
  "created_at": "2026-12-25T07:21:49.097731Z",
  "expires_at": null,
  "manage_token": "BIQAnAB1b-zp6fN9..."
}
```

There are no user accounts. Whoever holds the `manage_token` controls the link, and it is shown
only once. Send it in the `X-Manage-Token` header:

```bash
curl http://localhost:8000/api/v1/links/my-link/analytics -H "X-Manage-Token: <manage_token>"
```

```json
{
  "code": "my-link",
  "total_clicks": 3,
  "days": 30,
  "clicks": 3,
  "unique_visitors": 2,
  "clicks_by_day": {"2026-12-25": 3},
  "referrers": {"news.example": 2, "direct": 1},
  "devices": {"desktop": 2, "mobile": 1},
  "browsers": {"Chrome": 2, "Safari": 1}
}
```

## How a redirect works

```mermaid
flowchart LR
    A[GET /code] --> B{Over the<br/>rate limit?}
    B -- yes --> C[429]
    B -- no --> D{In Redis?}
    D -- yes --> F{Usable?}
    D -- no --> E[(MongoDB)] --> F
    F -- unknown --> G[404]
    F -- expired or deleted --> H[410]
    F -- yes --> I[302] -.-> J[Record click<br/>in background]
```

## Design decisions

**Random codes, with uniqueness left to the database.** Codes are 7 random base62 characters, so
links cannot be enumerated as they could with a counter. The app inserts first and retries if
MongoDB's unique index reports a collision. Checking before inserting would leave a race.

**Indexes match the queries.** `links.code` serves redirects. `clicks(code, clicked_at)` lets
analytics read only one link's clicks in one time range. A TTL index deletes clicks after 90 days.
Tests check the query plans, so an index cannot quietly stop being used.

**The cache cannot bring back a deleted link.** Suppose a slow request reads a link just before it
is deleted, then writes the old value to Redis. To prevent this, creating and deleting overwrite
the cache entry, while reads only fill an empty one (`SET NX`). Unknown codes are cached for a
minute, so repeated requests for them do not reach MongoDB either.

**Redis is optional at runtime.** If it fails, redirects fall back to MongoDB and rate limiting is
suspended. The trade-off is that a link deleted during an outage may keep working from the cache
for up to an hour after Redis returns.

**Rate limiting is atomic.** A Lua script counts and records each request in one step, so parallel
requests cannot exceed the limit. IPv6 clients are limited per /64 network.

**Redirects are `302` with `Cache-Control: no-store`.** Browsers cache a `301`, which would hide
clicks and keep deleted links working.

**Clicks are recorded after the response.** Analytics never slow a redirect down. Clicks still in
progress are lost if the process crashes, which is acceptable for statistics.

## Security

- Destinations must be `http` or `https`. Private networks, embedded credentials, blocked domains
  and links back to the service itself are rejected.
- Manage tokens are random 256-bit values, stored only as hashes and compared in constant time.
- Deleted codes stay reserved, so nobody can take over a link that has already been shared.
- Visitor IPs are never stored. Unique visitors are counted with a keyed hash that differs per link.
- The container runs as a non-root user.

## Configuration

Set these as environment variables or in `.env`.

| Variable | Default | Purpose |
| --- | --- | --- |
| `SECRET_KEY` | required | Keys the visitor hash (at least 16 characters) |
| `BASE_URL` | `http://localhost:8000` | Public address used in short links |
| `MONGO_URL` | `mongodb://localhost:27017` | MongoDB connection string |
| `MONGO_DB` | `hyperlink` | Database name |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis connection string |
| `CREATE_LIMIT` | `10` | Links created per client per minute |
| `MANAGE_LIMIT` | `60` | Manage and analytics requests per client per minute |
| `REDIRECT_LIMIT` | `120` | Redirects per client per minute |
| `BLOCKED_DOMAINS` | empty | Comma-separated domains to reject, including subdomains |

Behind a reverse proxy, set uvicorn's `FORWARDED_ALLOW_IPS` to the proxy's address. Otherwise all
visitors appear to share one IP and one rate limit.

## Development

You need Python 3.13. The tests use real MongoDB and Redis instances rather than mocks.
They clear the `hyperlink_test` database and Redis database 15.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
docker compose up -d mongo redis

pytest
ruff check . && ruff format --check .

uvicorn app.main:create_app --factory --reload
```

## Project structure

```text
app/
├── main.py          App factory, startup and error handling
├── config.py        Settings from the environment
├── database.py      MongoDB client and indexes
├── schemas.py       Request and response models
├── dependencies.py  Shared dependencies and manage-token check
├── links.py         Creating, resolving and deleting links
├── target.py        What a code currently leads to
├── codes.py         Short code generation and validation
├── cache.py         Redis cache for redirects
├── rate_limit.py    Sliding-window rate limiter
├── analytics.py     Click recording and aggregation
├── user_agent.py    Device and browser classification
├── url_safety.py    Destination URL checks
├── middleware.py    Security headers
└── routers/         HTTP endpoints
tests/               Unit and API tests
```

# Vacation OS — Backend Core (Phase 1 MVP)

Auth + Listings + Booking Engine, built with FastAPI, SQLAlchemy (async), and PostgreSQL.

This is deliberately scoped to three things: users can sign up as customers or owners,
owners list units, customers search and book them without ever double-booking a unit.
Everything else in the wider Vacation OS vision (chat, transportation, food, mobility, QR
access) builds on top of this foundation later — it is not in this slice on purpose.

## Architecture

Clean, layered structure so each piece can be tested and changed independently:

```
app/
  core/          # config, DB engine, JWT/password utils, domain exceptions
  models/        # SQLAlchemy ORM models (the source of truth for the schema)
  schemas/       # Pydantic request/response contracts
  repositories/  # Pure data access - no business rules
  services/      # Business rules live here (pricing, ownership checks, conflict checks)
  api/v1/        # HTTP layer - translates service exceptions into HTTP status codes
```

Request flow: `API route -> Service -> Repository -> DB`. Routes never touch the DB
directly, and repositories never contain business logic. This means you can, for example,
swap how bookings are priced without touching a single API route.

## The one design decision worth understanding

**Double-booking is prevented at two layers, on purpose:**

1. `BookingRepository.find_overlapping()` checks for date conflicts before insert, so a
   normal conflict returns a clean `409 Conflict` with a friendly message.
2. The database itself enforces it via a Postgres `EXCLUDE` constraint (see
   `alembic/versions/0001_initial_schema.py`), which is the actual source of truth.

Why both? Step 1 alone has a race condition: two people can pass the check at the same
instant and both get inserted. Step 2 closes that race at the database level — Postgres
physically cannot store two overlapping active bookings for the same unit, no matter how
many concurrent requests hit it. This was tested directly against a running Postgres
instance (not just assumed) before being included here.

## Getting started

```bash
cp .env.example .env
# edit .env: set a real JWT_SECRET_KEY (any long random string for local dev)

docker compose up --build
```

Then apply the migration (first time only):

```bash
docker compose exec api alembic upgrade head
```

API docs: http://localhost:8000/docs
Health check: http://localhost:8000/health

## Core endpoints

| Method | Path                                            | Auth           | Purpose                              |
|--------|-------------------------------------------------|----------------|---------------------------------------|
| POST   | /api/v1/auth/register                           | none           | Create a customer or owner account    |
| POST   | /api/v1/auth/login                              | none           | Get access + refresh tokens           |
| POST   | /api/v1/auth/refresh                            | refresh token  | Get a new access token                |
| POST   | /api/v1/units                                   | owner/admin    | List a new unit                       |
| GET    | /api/v1/units/search                            | none           | Search with filters (price, pool, etc.)|
| GET    | /api/v1/units/mine                              | owner/admin    | Owner's own listings                  |
| GET    | /api/v1/units/{id}                              | none           | Unit details                          |
| PATCH  | /api/v1/units/{id}                              | owning owner   | Update a listing                      |
| POST   | /api/v1/bookings                                | customer/admin | Book a unit for a date range          |
| GET    | /api/v1/bookings/mine                           | any user       | Your own bookings                     |
| GET    | /api/v1/bookings/{id}                           | any user       | Booking details                       |
| POST   | /api/v1/chat/conversations                      | customer       | Start (or resume) a chat about a unit |
| GET    | /api/v1/chat/conversations                      | any user       | Your conversations, with previews     |
| GET    | /api/v1/chat/conversations/{id}/messages        | participant    | Message history                       |
| POST   | /api/v1/chat/conversations/{id}/read             | participant    | Mark messages as read                 |
| WS     | /api/v1/chat/ws/{id}?token=...                  | participant    | Real-time send/receive                |
| POST   | /api/v1/units/{unit_id}/images                  | owning owner   | Upload a listing photo                |
| DELETE | /api/v1/units/{unit_id}/images/{image_id}       | owning owner   | Remove a listing photo                |

### Image upload notes

- Storage is behind a `StorageBackend` interface (`app/core/storage.py`). The shipped
  `LocalStorageBackend` writes to disk and serves files back out via a `/uploads` static
  mount - correct for a single-instance MVP, but local disk isn't shared across
  processes. When you scale to multiple API instances, write an `S3Backend` or
  `AzureBlobBackend` implementing the same two methods (`save`, `delete`) - nothing in
  `UnitService` or the routes needs to change.
- Uploads are validated by actually decoding the bytes with Pillow (`Image.open(...).verify()`),
  not just trusting the declared `Content-Type` header - a client claiming a file is
  `image/jpeg` doesn't make it one. This was tested directly: a plain text file renamed to
  `.jpg` is correctly rejected with a 422, while a real JPEG is accepted.
- Limits: 5MB per file (configurable via `MAX_UPLOAD_SIZE_MB`), 20 images per unit, JPEG/
  PNG/WEBP only.
- `app/main.py` creates the upload directory at startup if it doesn't exist yet - if you
  add `uploads/` to source control by accident, add it to `.gitignore` instead; uploaded
  files don't belong in git.

### Chat module notes

- One conversation per (unit, customer) pair — an owner with 5 properties and 3 inquiring
  customers gets up to 15 separate threads, matching how a customer actually thinks about
  it ("my chat about the Marina chalet"), not one giant merged thread.
- The WebSocket auth token goes in the query string (`?token=...`) because browsers can't
  attach custom headers to a WS handshake. Keep access-token lifetimes short for this
  reason (30 min default) and don't log raw query strings in production.
- `ConnectionManager` (`app/core/ws_manager.py`) is in-memory and single-process by
  design — correct for one API instance. The moment you run multiple instances behind a
  load balancer, swap it for Redis pub/sub; nothing in the service/repository layers
  needs to change when you do.
- Broadcasting includes the sender's own socket on purpose (so the same user logged in
  on two devices sees their own sent message on both). A single-device client should
  dedupe by message `id`, not assume it'll never see its own message echoed back.

**Two real bugs were found and fixed while testing this against a live Postgres instance
and real WebSocket connections (not just assumed to work):**

1. **Timestamp corruption in long-lived sessions.** Postgres's `now()`/`CURRENT_TIMESTAMP`
   returns the *transaction's start time*, not the current statement's time. A WebSocket
   connection holds one DB session open for its whole lifetime, and a read-only check at
   handshake time silently left a transaction open — so a message sent minutes later could
   get stamped with roughly "when the socket connected." Fixed two ways: (a) the handshake's
   check now explicitly rolls back before the message loop starts, so every send opens a
   fresh transaction, and (b) `Message.created_at` uses `clock_timestamp()` instead of
   `now()` as defense in depth, since it always reflects actual execution time regardless
   of transaction age.
2. **Expired-object crash on disconnect-adjacent access.** That same rollback expires
   every ORM object in the session, including the authenticated `user`. The code used to
   read `user.id` after the rollback, which tried to lazily reload it — and synchronous
   lazy-loading isn't legal inside async SQLAlchemy, so it crashed. Fixed by capturing
   `user_id` into a plain variable before the rollback.

Both were caught by actually running the server, opening two real WebSocket connections,
and checking the database's own row order — not by code review alone.

## Known, intentional gaps (Phase 2+)

- **No payments yet.** Bookings are created as `pending`. Wire Paymob/Fawry/Stripe once
  you have real owners signed up and confirmed pricing to charge. This needs real sandbox
  credentials from whichever gateway you pick before it can be built and tested properly -
  it's next once you've made that choice.
- **Search pagination counts via a full fetch** (see the comment in
  `unit_repository.py`) — fine at low listing volume, replace with a `COUNT(*)`
  subquery once you have more than a few thousand units.
- **Chat scales to one API process** (see the chat module notes above) — swap the
  in-memory `ConnectionManager` for Redis pub/sub before running multiple instances.
- **Local-disk image storage scales to one API process** too, for the same reason -
  swap `LocalStorageBackend` for S3/Azure once you run more than one instance.
- **No transportation, food, or mobility modules.** These depend on partnerships you
  haven't signed yet — build them once you have a real restaurant/transport partner to
  integrate, not before.

## .gitignore

If you're putting this under source control, make sure to exclude:

```
.env
__pycache__/
*.pyc
uploads/
```

## Migrations included

- `0001_initial_schema.py` — users, units, unit_images, bookings + the anti-double-booking
  `EXCLUDE` constraint
- `0002_add_chat.py` — conversations, messages

## Running tests locally without Docker

If you want to poke at it directly:

```bash
pip install -r requirements.txt --break-system-packages
# point DATABASE_URL in .env at any reachable Postgres instance
alembic upgrade head
uvicorn app.main:app --reload
```

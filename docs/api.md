# API Reference

Base URL (development): `http://127.0.0.1:8000/api/`

## Response format

Success:

    { "success": true, "data": ... }

Error:

    { "success": false, "message": "...", "errors": ... }

Python stack traces are never sent to the client.

## Authentication rules

- Send the access token on protected endpoints: `Authorization: Bearer <access>`
- Access token lifetime: 15 minutes. Refresh token lifetime: 7 days.
- Refresh tokens rotate: every refresh returns a NEW refresh token and the old one is blacklisted.
- Register, login, refresh and logout are public (no token needed).
- Everything else is private by default.

## Endpoints (Phase 12)

### GET /api/health/
Public. Returns `{ "status": "ok", "service": "ai-voice-saas-api" }`.

### POST /api/auth/register/
Public. Throttle: 10/hour per IP.

Body: `email`, `password`, `full_name` (optional)

| Status | Meaning |
|---|---|
| 201 | Account created. `data` is the user (no password). |
| 400 | Validation failed (duplicate email, weak password, bad email). |
| 429 | Too many requests. |

The role is always `USER`. `role` or `is_staff` sent by the client is ignored.

### POST /api/auth/login/
Public. Throttle: 5/min per IP.

Body: `email`, `password`

| Status | Meaning |
|---|---|
| 200 | `data` = `access`, `refresh`, `user` |
| 401 | Invalid email or password (same message for both), or inactive user. |
| 429 | Too many attempts. |

### POST /api/auth/refresh/
Public.

Body: `refresh`

| Status | Meaning |
|---|---|
| 200 | `data` = new `access` and new `refresh`. The old refresh token is now blacklisted. |
| 401 | Refresh token invalid, expired or already used. |

### POST /api/auth/logout/
Public (works even if the access token has expired).

Body: `refresh`

| Status | Meaning |
|---|---|
| 200 | Refresh token blacklisted. Also 200 if it was already invalid. |
| 400 | `refresh` missing. |

The access token stays valid until it expires (max 15 minutes).

### GET /api/profile/
Private. Returns the logged-in user's own data: `id`, `email`, `role`, `full_name`, `preferred_language`, `created_at`.

### PUT /api/profile/
Private. Body (partial allowed): `full_name`, `preferred_language`.
`role` and `email` cannot be changed here.

| Status | Meaning |
|---|---|
| 200 | Updated user returned. |
| 400 | Validation failed. |
| 401 | Missing or invalid access token. |

## Frontend note (decision J3)

Access token is kept in memory, refresh token in localStorage.
All token code lives in one file: `frontend/src/services/tokenStorage.js`.





### GET /api/admin/ping/
Admin only (`role = ADMIN`). Temporary endpoint that proves the admin permission works.

| Status | Meaning |
|---|---|
| 200 | `data` = `status`, `role` |
| 401 | Missing or invalid access token. |
| 403 | Logged in, but role is not ADMIN. |

Permission class: `apps.accounts.permissions.IsAdminRole` (checks `role`, not `is_staff`).
Admin users are created with `python manage.py createsuperuser` (role becomes ADMIN automatically). There is no API to become admin.


## Frontend auth flow (Phase 14)

- Token code lives only in `frontend/src/services/tokenStorage.js` (decision J3).
  Access token: memory. Refresh token: localStorage.
- `frontend/src/services/api.js` adds the access token to every request.
  On a 401 it refreshes once, retries the request, and if refresh fails it
  clears tokens and fires the `auth:logout` event.
- Auth endpoints (`/auth/*`) never trigger a refresh, so a wrong password
  does not start a refresh loop.
- On page load `AuthContext` restores the session once with the refresh token
  (guarded against React StrictMode running effects twice, because refresh
  tokens rotate and can be used only once).
- Route guards: `GuestRoute` (/login, /register), `ProtectedRoute`
  (logged-in users), `AdminRoute` (role ADMIN). These only hide pages.
  The backend `IsAdminRole` permission is the real protection.
- Register logs the user in automatically.
- Known limitation: a refresh token in localStorage can be read by any
  script on the page (XSS). Accepted for the MVP. Moving it to an HttpOnly
  cookie only needs changes in `tokenStorage.js` and the backend.


  
## Voice profiles (Phase 17)

All endpoints are private. A user only ever sees their own profiles; another
user's profile returns 404 (not 403), so its existence is not revealed.

| Method | URL | Purpose |
|---|---|---|
| GET | `/api/voices/` | List own profiles (no pagination yet) |
| POST | `/api/voices/` | Create: `name`, `description` (optional), `consent` (must be true) |
| GET | `/api/voices/{id}/` | One profile |
| PATCH | `/api/voices/{id}/` | Change `name` / `description` only |
| DELETE | `/api/voices/{id}/` | Delete (DB row; storage files are handled in Phase 22) |

Rules:
- `consent` must be `true` on create, otherwise 400. The server sets
  `consent_accepted_at` and `consent_version` ("v1"). Consent cannot be edited later.
- `status`, `status_message`, `user` are never accepted from the client. New profiles are PENDING.
- Name: trimmed, 1 to 100 characters, unique per user (case-insensitive). Duplicate gives 400.
- PUT is not allowed (405). Use PATCH.
- Admin endpoints for all voices come in Phase 37.



### POST /api/voices/{id}/upload/ (Phases 19-20)
Private, owner only (another user's profile returns 404). Throttle: 20/hour.
Multipart form: `file` (required). Any `duration_sec` sent by the client is ignored;
the server measures it. Limits and checks: see audio.md.

| Status | Meaning |
|---|---|
| 201 | Sample saved. `data` includes id, kind, format, size_bytes, duration_sec, sample_rate, channels, is_active, warnings |
| 400 | File rejected (empty, too large, unsupported type, unreadable, too short, too long, no audio, video). `message` is the first reason, `errors` lists all |
| 401 | Not logged in |
| 404 | Profile does not exist or belongs to someone else |
| 502 | Storage failed (nothing is saved in the database) |
| 503 | Audio checking or processing tools (FFmpeg) are unavailable (nothing is stored)|

Rules:
- The audio content is checked BEFORE anything is stored. A rejected file is never uploaded.
- Stored in the private `voice-samples` bucket at `{user_id}/{profile_id}/{uuid}.{ext}`;
  the client's filename is never used.
- A new valid upload makes the previous original sample inactive, and sets the profile
  to PENDING with an empty `status_message`.
- A rejected upload sets the profile to REJECTED with the reason in `status_message`,
  but only if the profile has no active good sample. A bad upload never damages
  a profile that already has a good sample.
- `warnings` (silence, clipping, very quiet, low sample rate) do not block the upload;
  they are also saved in the sample's validation notes.
- A successful upload also creates a PROCESSED sample (WAV, mono, 24 kHz) and sets the profile to APPROVED. - A processing failure returns 400 and sets FAILED, only if the profile has no good sample already.



### GET /api/voices/{id}/sample-url/ (Phase 22)
Private, owner only (404 for others). Returns `{ "url": "...", "expires_in": 60 }`:
a 60-second signed link to the prepared (processed WAV) sample. The bucket stays private.
404 if there is no prepared sample yet, 502 if signing fails.

Storage cleanup: deleting a profile removes all its files from storage; a new upload removes
the replaced files. If a delete fails, the action still succeeds and the path is logged as
`ORPHAN storage file` for later cleanup.




## Rate limits (fixed in Phase 26)
`ScopedRateThrottle` is now enabled globally in settings. Before this fix the limits for
login (5/min), register (10/hour) and upload (20/hour) were written in settings but were NOT
applied. A test now proves it: the 6th wrong login returns 429.

## Generations (Phase 26)
All endpoints are private and show only the user's own data (another user's id returns 404).
Phase 26 only creates and reads the request. The audio is produced by the worker in Phase 28,
so a new generation stays PENDING for now.

| Method | URL | Purpose |
|---|---|---|
| POST | `/api/generations/` | Body: `voice_profile`, `language`, `text`. Returns 201 with status PENDING |
| GET | `/api/generations/` | Own generations, newest first (max 100), text preview of 100 characters |
| GET | `/api/generations/{id}/` | Full detail |
| GET | `/api/generations/{id}/status/` | Small response for polling |

Rules:
- The voice profile must be yours, APPROVED, and have a prepared sample (else 400).
- Languages: `en`, `hi`. `ur` is rejected with a clear message (model does not support it).
- Text: trimmed, 1 to 200 characters.
- `status`, `user`, `error_message` are never accepted from the client.
- Limits: 10 creations per hour (429), and at most 3 PENDING/PROCESSING at the same time (429).
- Usage is NOT recorded here. It is counted when a generation COMPLETES (Phase 28 and 35).
- If the voice profile is deleted later, the history keeps the voice name (snapshot).
### Generation jobs (Phase 28)
POST /api/generations/ now also queues the background job. If the queue is unavailable the
generation is marked FAILED and the response is 503. Status values: PENDING, PROCESSING,
COMPLETED, FAILED. Poll GET /api/generations/{id}/status/ (the frontend polling comes in Phase 29).
When a generation completes a usage record (characters) is created.

### Generation history (Phase 31)
All private, own data only (another user's id returns 404).

| Method | URL | Purpose |
|---|---|---|
| GET | `/api/generations/history/` | Paged history: 20 per page, newest first |
| DELETE | `/api/generations/{id}/` | Delete one generation and its stored audio |

History query: `?page=N` (default 1) and optional `?status=COMPLETED|FAILED|PENDING|PROCESSING`.
Page size is fixed on the server. A page past the last one returns an empty list.
Invalid page or status returns 400. Response: `{ items, page, pages, count }`. Each item has
id, voice_name, language, text_preview (100 characters), char_count, status, error_message,
created_at, finished_at, duration_sec and has_audio. The full text is only in the detail endpoint.

Delete rules:
- Only COMPLETED or FAILED generations can be deleted. PENDING or PROCESSING returns 409.
- The row and its audio record are deleted, then the file is removed from storage. A failed
  storage delete does not fail the request (it is logged as an ORPHAN file).
- Usage records are kept (their generation link becomes empty), so history cleanup never
  lowers what a user has already used.
- Play and download links come in Phases 32 and 33.

### GET /api/generations/{id}/download-url/ (Phase 33)
Private, owner only. Returns `{ url, filename, expires_in }`: a 5 minute signed link that makes
the browser SAVE the file (the storage server answers with Content-Disposition: attachment).
Another user's id, a FAILED generation, or one without audio returns 404. Storage failure returns
502 without internal details. Limit: 60 per hour per user.

- The file name is built on the server from the stored voice name and the creation date, for
  example `My-Voice_2026-11-29.wav`. Only A-Z, a-z, 0-9, `-` and `_` are kept, at most 60
  characters. The client cannot choose the name.
- A voice name with no Latin letters (for example Urdu) becomes `audio_<date>.wav`.
- Format: WAV, 16-bit mono 24 kHz. No MP3 yet.
- The link is created when the user presses Download. It is not stored or logged.

### GET /api/dashboard/ (Phase 34)
Private, own data only, read only. One call returns:
`voices` (total, approved), `generations` (total, completed, failed, active), `usage`
(characters, seconds), `recent` (the 5 newest generations, same fields as History) and `credits`
(always null until the credits system exists).

- `generations` counts what is still in History. `usage` is read from usage records, which are kept
  when a generation is deleted, so after a delete the two numbers can differ on purpose.
- Four database queries in total (a test enforces this).
- No rate limit: it is a read-only call made once per page load.

---
name: Backend Google auth endpoint
overview: Extend the existing FastAPI auth service ([Hackathon/api-services](relative to your machine)) with a new `POST /api/v1/auth/google` route that verifies a Supabase user JWT from the SPA, upserts a `User` row, and returns the same `TokenResponse` shape as email/password login—without overloading `POST /auth/login`.
todos:
  - id: cfg-supabase-jwt
    content: Add SUPABASE_JWT_SECRET (and optional issuer) to Settings + .env.example
    status: pending
  - id: migration-oauth-user
    content: "Alembic 0003: nullable password_hash, unique supabase_sub on users"
    status: pending
  - id: model-user-update
    content: Update User ORM + ensure register/login still valid for password users
    status: pending
  - id: service-supabase-verify
    content: "AuthService: verify Supabase JWT, upsert user, return access+refresh"
    status: pending
  - id: router-post-google
    content: POST /api/v1/auth/google in auth.py returning TokenResponse
    status: pending
  - id: manual-test-curl
    content: "Document curl flow: Bearer supabase token → app tokens → protected API"
    status: pending
isProject: false
---

# Backend: Google (Supabase) auth endpoint

## Codebase (actual paths on disk)

Backend lives next to the frontend: `**Hackathon/api-services/**` (not inside `code-whisperer-218`). Key files today:


| Area         | File                                                                                                                                                                                       |
| ------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| App + prefix | [api-services/app/main.py](file:///Users/dungviet/Project/HBLAB/Hackathon/api-services/app/main.py) — `API_PREFIX = "/api/v1"`                                                             |
| Routes       | [api-services/app/routers/auth.py](file:///Users/dungviet/Project/HBLAB/Hackathon/api-services/app/routers/auth.py) — `/register`, `/login`, `/refresh`                                    |
| Service      | [api-services/app/services/auth_service.py](file:///Users/dungviet/Project/HBLAB/Hackathon/api-services/app/services/auth_service.py) — bcrypt + your own JWT access/refresh               |
| User model   | [api-services/app/models/user.py](file:///Users/dungviet/Project/HBLAB/Hackathon/api-services/app/models/user.py) — **requires** `password_hash` and `full_name` (blocks OAuth-only users) |
| Config       | [api-services/app/config.py](file:///Users/dungviet/Project/HBLAB/Hackathon/api-services/app/config.py)                                                                                    |
| Schemas      | [api-services/app/schemas/auth.py](file:///Users/dungviet/Project/HBLAB/Hackathon/api-services/app/schemas/auth.py)                                                                        |


Existing `**POST /api/v1/auth/login`** stays **email + password** only ([LoginRequest](file:///Users/dungviet/Project/HBLAB/Hackathon/api-services/app/schemas/auth.py)).

---

## Design

1. **New route** — `POST /api/v1/auth/google` (or `/auth/oauth/google` if you prefer naming consistency).
2. **Request** — Accept the Supabase **user** access token the SPA gets after Google OAuth:
  - Prefer `Authorization: Bearer <supabase_access_token>` (reuses HTTP semantics; optional body duplicate if you want).
3. **Verify Supabase JWT** — On the server, decode and verify with Supabase’s **JWT secret** (Dashboard: Project Settings → API → JWT Secret). Use `python-jose` with `algorithms=["HS256"]`, validate `exp`, and optionally `iss` / `aud` per [Supabase JWT docs](https://supabase.com/docs/guides/auth/jwt-fields). Add `SUPABASE_JWT_SECRET` (and optionally `SUPABASE_URL` for issuer checks) to [app/config.py](file:///Users/dungviet/Project/HBLAB/Hackathon/api-services/app/config.py) via environment variables—**never commit the real secret**.
4. **Claims to use** — At minimum `sub` (Supabase user UUID string), `email`, and display name from `user_metadata` (e.g. `full_name` / `name`) for `User.full_name`.
5. **Database: OAuth-capable users** — Today `password_hash` is `NOT NULL` ([0001_initial_schema](file:///Users/dungviet/Project/HBLAB/Hackathon/api-services/alembic/versions/0001_initial_schema.py)). Add an Alembic migration, e.g. `0003_oauth_users.py`:
  - Make `password_hash` **nullable** (OAuth-only users have `NULL`).
  - Add `**supabase_sub`** (or `external_auth_id`): `String`, **unique**, **nullable**, indexed — to find/link the same person on repeat logins and to avoid duplicate emails.
  - Optional: `auth_provider` enum/string (`local` | `google`) for auditing.
6. **Upsert logic in `AuthService`** — New method e.g. `login_with_supabase_token(token: str) -> tuple[str, str]`:
  - Verify JWT → extract `sub`, `email`, name.
  - If user exists by `supabase_sub`, refresh profile fields if needed, issue your `access_token` + `refresh_token` (same as [login](file:///Users/dungviet/Project/HBLAB/Hackathon/api-services/app/services/auth_service.py)).
  - Else if user exists by **email** but `supabase_sub` is empty (legacy password user): decide policy — **link** account (set `supabase_sub`) or return **409**; document the choice.
  - Else create `User` with `password_hash=None`, `full_name` from metadata, `email`, `supabase_sub=sub`.
7. **Response** — Reuse `**TokenResponse`** (`access_token`, `refresh_token`, `token_type`) so the frontend stores one token type for fleet APIs, identical to credential login.
8. **Security notes**
  - Rate-limit the new endpoint (Kong/nginx or middleware) to reduce token brute-force noise.
  - Log verification failures without logging the full token.
  - CORS is already permissive in [main.py](file:///Users/dungviet/Project/HBLAB/Hackathon/api-services/app/main.py); tighten `allow_origins` for production.
9. **Alignment with frontend plan** — The SPA calls this new URL after `SIGNED_IN` with Supabase; payload matches this contract.

```mermaid
sequenceDiagram
  participant SPA
  participant Supabase
  participant API as FastAPI_auth

  SPA->>Supabase: Google OAuth
  Supabase->>SPA: supabase_access_token
  SPA->>API: POST auth/google Bearer supabase_access_token
  API->>API: verify with SUPABASE_JWT_SECRET
  API->>API: upsert User issue app JWTs
  API->>SPA: TokenResponse
```



---

## Implementation order (backend repo)

1. Config: `SUPABASE_JWT_SECRET` (+ optional issuer validation fields).
2. Migration: nullable `password_hash`, add `supabase_sub` unique.
3. Update SQLAlchemy `User` model to match migration; adjust `register`/`login` if any code assumes `password_hash` is always set (queries should use `verify_password` only for local login).
4. `AuthService.login_with_supabase_token` + small helper to verify Supabase JWT.
5. Pydantic: optional empty body or a tiny `GoogleAuthRequest` if not using header-only.
6. `auth.py` router: new `POST /google` delegating to service; map `ValueError` / invalid token to **401**.
7. Manual test: obtain a real Supabase JWT from the frontend `.env` project, `curl` the new endpoint, then call a protected route with returned `access_token`.

---

## Out of scope (unless you want them)

- Google ID token verification directly with Google (redundant if Supabase is already the IdP).
- Automatic OpenAPI client generation for the SPA (can follow later).


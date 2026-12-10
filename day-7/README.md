# Day 7: Authentication & Security

The Day 6 User API, extended with registration, login, protected routes and roles. The notes below cover the topics of the day: how to prove who a user is (authentication), what they may do (authorization), and how to keep tokens, passwords and secrets safe. Each section compares the options with their tradeoffs and use cases.

## Setup

Requirements: the PostgreSQL container from Day 3. Day 7 uses its own database, `task_tracker_auth`, so the Day 5 and Day 6 databases are left as they are.

```bash
cd day-7
createdb -h localhost -U postgres_admin task_tracker_auth
cp .env.example .env               # fill in DATABASE_URL and JWT_SECRET_KEY (command inside)
uv sync
uv run alembic upgrade head        # Day 5 tables + password_hash + role
uv run fastapi dev app/main.py     # http://127.0.0.1:8000/docs, "Authorize" button to log in
uv run python -m app.make_admin you@example.com   # after registering: makes the first admin
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
```

Postman / Newman (server running, with an admin account):

```bash
npx newman run postman/auth-api.postman_collection.json \
  --env-var adminEmail=you@example.com --env-var adminPassword='your password'
```

## Structure

| File | Contents |
|------|----------|
| `app/security.py` | Argon2id hashing, JWT creation, `get_current_user`, `require_admin`, audit logger |
| `app/routers/auth.py` | `/auth/register`, `/auth/login` |
| `app/routers/users.py` | `/users` routes with authentication and role checks |
| `app/config.py` | settings from env / `.env`: secrets without defaults, CORS origins |
| `app/main.py` | app, CORS, security headers, 422 and database error handlers, logging |
| `app/schemas.py` | `UserRegister`, `UserUpdate`, `UserRead`, `Token`, `RoleUpdate` |
| `app/models.py` | Day 6 models + `User.password_hash` and `User.role` |
| `app/make_admin.py` | command that makes an existing user an admin |
| `migrations/` | Day 5 migrations + `add password_hash` + `add role` (with the `user_role` enum) |
| `tests/` | pytest: one file per area (auth, RBAC, config/CORS, exposure, users) |
| `postman/auth-api.postman_collection.json` | every endpoint, valid and invalid requests, member and admin |
| `docs/` | reference PDFs (NIST, RFCs) |

## Endpoints

| Method | Path | Who | Body | Success | Errors |
|--------|------|-----|------|---------|--------|
| POST | `/auth/register` | public | `UserRegister` (JSON, password ≥ 15 characters, no `role`) | 201 + user | 409 email taken, 422 |
| POST | `/auth/login` | public | form: `username` (the email), `password` | 200 + `{access_token, token_type, expires_in}` | 401 incorrect email or password |
| GET | `/users/me` | logged in | | 200 + own user | 401 |
| GET | `/users` | admin | | 200 + list | 401, 403, 422 |
| GET | `/users/{user_id}` | own account or admin | | 200 + user | 401, 403, 404, 422 |
| PATCH | `/users/{user_id}` | own account or admin | `UserUpdate` (no `role`) | 200 + user | 401, 403, 404, 409, 422 |
| DELETE | `/users/{user_id}` | own account or admin | | 204 | 401, 403, 404, 409 still owns data |
| PATCH | `/users/{user_id}/role` | admin, not on themselves | `{"role": "member" \| "admin"}` | 200 + user | 400 own role, 401, 403, 404, 422 |

- The token goes in the `Authorization: Bearer <token>` header and expires after 30 minutes.
- **401:** missing, invalid or expired token. **403:** valid token, not allowed.
- A member gets 403 for any other id, even one that doesn't exist, so ids can't be probed.

## Assignment

| # | Task | How |
|---|------|-----|
| 1 | Registration with secure password hashing | `pwdlib` Argon2id (64 MiB, t=3, p=4) with a random salt per password; only `password_hash` is stored; `UserRead` has no password field |
| 2 | Login with JWT and access-token expiry | `OAuth2PasswordRequestForm`; PyJWT HS256 token with `sub`, `iat`, `exp` (30 min); one message for every failure; dummy hash for unknown emails (equal timing); `Cache-Control: no-store`; hash upgraded on login if settings change |
| 3 | `current_user` dependency, protected routes | `get_current_user` checks signature, fixed algorithm, required `exp`/`iat`/`sub`, then loads the user from the database; the whole `/users` router depends on it (deny by default) |
| 4 | RBAC rule | `role` column (`member`/`admin`, default `member`), read from the database on each request; `require_admin` for listing users and changing roles; own-account-or-admin rule for user routes; `extra="forbid"` refuses a `role` field from clients; a `role` claim in a token is ignored |
| 5 | CORS and secrets from the environment | exact origins from `CORS_ORIGINS` (`"*"` refused), only the used methods and headers, no credentials; `DATABASE_URL` and `JWT_SECRET_KEY` required (no defaults), `SecretStr`, key ≥ 32 characters; Alembic reads the URL from the same settings |
| 6 | No sensitive data in responses or logs | response schemas without hashes; 422 errors without the rejected `input` (no echoed passwords); database errors answered generically, constraint logged server-side; audit log with ids and IPs only; `no-store`, `nosniff`, `frame-ancestors 'none'` headers |

Not in the assignment, and left as next steps (see the notes): refresh tokens and logout/revocation, login rate limiting and lockout, MFA, HTTPS with HSTS at a reverse proxy, hiding the `server: uvicorn` header (`uvicorn --no-server-header`).

## Hands-on results

Run against `task_tracker_auth` on the Day 3 PostgreSQL container.

| Check | Result |
|-------|--------|
| `uv run pytest -q` | 38 passed |
| Newman, `postman/auth-api.postman_collection.json` | 24 requests, 47 assertions, 0 failed |
| `ruff check` / `ruff format --check` | clean |
| `alembic upgrade` / `downgrade -1` / `upgrade`, `alembic check` | works both ways; models match the database |
| Server log after the Newman run | audit events for every action; no password, token, hash or email in it |

Audit log from that run:

```text
INFO app.audit user_registered user=01a25d2f-dd71-...
WARNING app integrity_error constraint=uq_users_email path=/auth/register
WARNING app.audit login_failed ip=127.0.0.1
INFO app.audit login_ok user=01a25d2f-dd71-... ip=127.0.0.1
WARNING app.audit invalid_token reason=InvalidSignatureError ip=127.0.0.1
WARNING app.audit access_denied user=01a25d2f-dd71-... reason=admin_only
WARNING app.audit access_denied user=01a25d2f-dd71-... reason=other_account
INFO app.audit role_changed by=01a25d2f-d2fc-... user=01a25d2f-dd71-... role=admin
INFO app.audit user_deleted by=01a25d2f-d2fc-... user=01a25d2f-dd71-...
```

## Notes

### 1. Authentication vs authorization

| | Authentication (AuthN) | Authorization (AuthZ) |
|---|---|---|
| Question | **Who are you?** | **What are you allowed to do?** |
| Input | credentials: password, token, key, certificate, passkey | the identity + the resource + the action |
| Happens | first, once per login (then a token or session proves it) | on **every** request, for every resource |
| Failure status | **401 Unauthorized**: no credentials, or wrong/expired ones | **403 Forbidden**: identity known, but not allowed |
| Example | `POST /auth/login` checks the password | only an admin may delete another user |

- The name `401 Unauthorized` is historical; it means "unauthenticated". A 401 response carries a `WWW-Authenticate` header that says which scheme to use (e.g. `Bearer`).
- Authorization depends on authentication: you can't decide what someone may do before you know who they are.
- Hiding a resource can be a 404 instead of a 403 when even its existence is private (e.g. another user's invoice).

### 2. Ways to authenticate, compared

| Method | How it works | Revoke it | Good for | Weak points |
|--------|--------------|-----------|----------|-------------|
| **Server-side session** | login creates a session row (or Redis key); the browser gets a random session ID in a cookie | delete the row: instant | server-rendered sites, SPAs on the same site | server must store and look up state; cookies need CSRF protection |
| **JWT (self-contained token)** | login returns a signed token holding the user id and expiry; the server checks the signature, no lookup | hard: valid until `exp` unless you add a deny list | APIs, mobile apps, many services verifying the same token | can't be revoked cheaply; payload is readable; easy to misconfigure |
| **Opaque access token** | a long random string stored (hashed) in the database, sent as `Bearer` | delete the row | APIs that need instant revoke, personal access tokens | a database lookup on every request |
| **API key** | a long random key per client, sent in a header | delete the key | server-to-server, third-party integrations, usage metering | identifies an app, not a person; often long-lived and leaked in code |
| **HTTP Basic** | `Authorization: Basic base64(user:password)` on every request | change the password | internal tools, quick scripts behind HTTPS | password sent on every request; no logout |
| **OAuth 2.0 / OpenID Connect** | an identity provider (Google, Microsoft, Keycloak) logs the user in and issues tokens; OAuth 2.0 is for *authorization*, OIDC adds *authentication* (the ID token) | at the provider | "Log in with Google", single sign-on, third-party access to an API | complex; must validate `iss`, `aud`, `exp`, signature; depends on the provider |
| **Mutual TLS (mTLS)** | the client also presents a certificate during the TLS handshake | revoke the certificate | service-to-service inside a company, banking/IoT devices | certificate management; not for public websites |
| **Passkeys / WebAuthn (FIDO2)** | the device signs a challenge with a private key bound to the site; no shared secret | remove the key | phishing-resistant login for people | newer; needs account recovery planning |
| **MFA** (TOTP app, passkey, SMS) | a second factor on top of the password | per factor | any account worth protecting, required for admins | extra step for users; SMS is the weakest factor |

Rules of thumb:

- **People in a browser:** a session cookie (or a short-lived token in an HttpOnly cookie) is the simplest safe default.
- **Mobile apps and APIs used by many clients:** short-lived access tokens (JWT or opaque) + refresh tokens.
- **Machines:** API keys or OAuth 2.0 client credentials; mTLS inside a private network.
- **Don't build login yourself** when an identity provider fits (SSO, social login, MFA, passkeys come with it). This day builds it to learn how it works.
- MFA is "by far the best defense against the majority of password-related attacks" (OWASP); per a Microsoft analysis quoted by OWASP, it would have stopped 99.9% of account compromises.

### 3. Sessions vs JWTs

| | Server-side session | JWT |
|---|---|---|
| State | stored on the server; the cookie is only an ID | stored in the token; the server keeps nothing |
| Per request | look up the session (DB / Redis) | verify the signature (CPU only) |
| Logout / revoke | delete the session: works at once | token stays valid until `exp`; needs a deny list (which brings state back) |
| Role or ban changes | apply at once | apply when the token expires, unless the server reloads the user |
| Size | ~32-byte ID | hundreds of bytes, grows with claims (servers often cap headers at 8 KB) |
| Scaling | needs a shared store across servers | any server with the key can verify it |
| Across domains / services | cookies are tied to one site | easy: one token, many APIs (SSO) |
| Data exposure | nothing on the client | payload is base64url, **readable by anyone** |
| Typical attack | CSRF (cookie sent automatically), session fixation | stolen token, `alg` tricks, weak secret, no expiry |

- **Use sessions** for a classic web app on one domain where instant logout matters (banking, admin panels).
- **Use JWTs** when several services must verify the user without calling a central store, or for mobile/API clients.
- **Common hybrid:** a short-lived JWT access token (5-15 min) + a refresh token stored server-side. Revocation is then fast enough (at most one access-token lifetime), and normal requests need no lookup.
- OWASP's JWT cheat sheet warns that using JWTs as sessions needs "a solution for managing session invalidation", and a deny list "might defeat the benefits of stateless sessions".

### 4. JSON Web Tokens (JWT)

A JWT (RFC 7519) is three base64url parts joined by dots: `header.payload.signature`.

```text
header   {"alg": "HS256", "typ": "JWT"}
payload  {"sub": "0193b6...", "iat": 1765353600, "exp": 1765355400}
signature = HMAC-SHA256(base64url(header) + "." + base64url(payload), secret)
```

- **Signed, not encrypted.** Anyone can decode the payload (paste it into jwt.io). The signature only proves it wasn't changed. "Do not put secret information in the payload or header elements of a JWT unless it is encrypted" (jwt.io). Encrypted JWTs (JWE) exist but are rarely needed.
- **Registered claims:**

  | Claim | Meaning |
  |-------|---------|
  | `sub` | subject: who the token is about (a unique, stable user id as a string) |
  | `exp` | expiry (seconds since 1970); reject the token after it |
  | `iat` | issued at |
  | `nbf` | not before |
  | `iss` | issuer: who created it |
  | `aud` | audience: which API it is for |
  | `jti` | token id: unique per token; used for deny lists |

- **Signing algorithms:**

  | Algorithm | Key | Use when | Tradeoff |
  |-----------|-----|----------|----------|
  | HS256 / HS384 / HS512 (HMAC) | one shared secret | the same app signs and verifies | every verifier can also **create** tokens; secret must be long and random |
  | RS256 / PS256 (RSA) | private key signs, public key verifies | other services or third parties verify | bigger tokens, key management |
  | ES256 / ES384 / EdDSA (elliptic curve) | private/public key pair | same as RSA, smaller and faster | fewer old libraries support EdDSA |

- **Validating a JWT** (RFC 8725, OWASP REST Security):
  1. Verify the signature with a key and an algorithm **chosen by the server** (`algorithms=["HS256"]`), never the `alg` from the token header.
  2. Reject `"alg": "none"` (unsigned tokens).
  3. Check `exp` (and `nbf`); require `exp` to be present.
  4. Check `iss` and `aud` when several issuers or APIs exist.
  5. Don't trust key hints in the header (`jku`, `x5u`, `jwk`) without an allow-list.
  6. Treat the claims as input: load the user from the database and check they still exist and are active.
- **Secret strength:** HMAC secrets need at least as many random bits as the hash output (256 bits for HS256). "Human-memorizable passwords MUST NOT be directly used as the key to a keyed-MAC algorithm such as HS256" (RFC 8725). Generate one with `openssl rand -hex 32` or `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
- **Keep the payload small:** an id and expiry, not the whole profile or a permission list.

### 5. Access tokens vs refresh tokens

| | Access token | Refresh token |
|---|---|---|
| Purpose | sent with every API request | used only to get a new access token |
| Lifetime | short: 5-30 minutes | long: days or weeks |
| Sent to | every API endpoint (`Authorization: Bearer ...`) | only the token endpoint |
| Format | often a JWT | usually opaque, stored (hashed) in the database |
| If stolen | usable until it expires | usable until revoked; much more valuable |
| Revocation | wait for expiry (or deny list) | delete the row |

- **Why two tokens:** a short access token limits the damage of a leak, and the refresh token keeps the user logged in without asking for the password again.
- **Rotation:** each refresh returns a *new* refresh token and invalidates the old one. If an old one is used again, someone copied it: revoke the whole family and force a new login. RFC 9700 requires refresh tokens for public clients (SPAs, mobile apps) to be "sender-constrained or use refresh token rotation".
- **Expiry choices:** shorter access tokens = faster revocation but more refresh calls. Common values: access 15 min, refresh 7-30 days, plus an absolute session limit.
- NIST SP 800-63B-4 sets reauthentication limits by assurance level: at most 30 days at AAL1; at AAL2 at most 24 hours overall and 1 hour of inactivity; at AAL3 12 hours and 15 minutes.

### 6. Logout and token revocation

| Approach | How | Instant? | Cost |
|----------|-----|----------|------|
| Short expiry only | the client deletes the token; it dies within minutes | no | none |
| Delete the refresh token | logout removes it from the database | access token lives until `exp` | one delete |
| Deny list by `jti` | store revoked `jti` values until their `exp` (Redis with TTL) | yes | a lookup per request |
| Token version / "logout everywhere" | `users.token_version`; tokens carry it; bump it to kill all tokens | yes | a user lookup per request |
| Server-side sessions | delete the session | yes | a lookup per request |

- Deleting the token on the client is not a logout: a stolen copy still works.
- Also revoke tokens after a password change, a role change, or a suspected breach.
- For cookie sessions, `Clear-Site-Data: "cookies", "storage"` on the logout response clears the browser side.

### 7. Where the client stores the token

| Storage | Read by JavaScript? | Sent automatically? | Main risk | Use it for |
|---------|---------------------|---------------------|-----------|------------|
| `localStorage` | yes | no | **XSS**: one injected script steals it; it survives restarts | non-sensitive preferences only |
| `sessionStorage` | yes | no | XSS (lives until the tab closes) | short-lived, non-critical data |
| JavaScript memory (a variable) | yes | no | XSS while the page is open; lost on reload | access tokens in an SPA, with a refresh cookie |
| **HttpOnly cookie** (`Secure; SameSite=Lax/Strict`) | **no** | yes, to its site | **CSRF**: other sites can trigger requests that carry it | session IDs, refresh tokens |
| iOS Keychain / Android Keystore | only by the app | no | a rooted or jailbroken device | tokens in mobile apps |

- **XSS vs CSRF:** web storage protects against CSRF but not XSS; HttpOnly cookies protect against XSS theft but need CSRF defenses (SameSite, CSRF tokens, checking `Origin`).
- OWASP: "Do not store session identifiers in local storage as the data is always accessible by JavaScript. Cookies can mitigate this risk using the httpOnly flag."
- **Cookie attributes:**

  | Attribute | Effect |
  |-----------|--------|
  | `HttpOnly` | JavaScript can't read it |
  | `Secure` | only sent over HTTPS |
  | `SameSite=Strict` | never sent on requests started by other sites |
  | `SameSite=Lax` | sent on top-level navigations (clicking a link), not on cross-site `fetch` or form POSTs; Chrome's default when unset |
  | `SameSite=None` | always sent; requires `Secure`; needed for cross-site APIs |
  | `Max-Age` / `Expires` | lifetime; without them the cookie ends with the browser session |
  | `Path`, `Domain` | narrow where it is sent; leave `Domain` unset; the `__Host-` name prefix enforces this |

- **Backend-for-frontend (BFF):** the SPA talks to its own server with a cookie; that server holds the real tokens. Safest for browsers, but one more component.
- Tokens never go in URLs (`?token=...`): URLs end up in logs, browser history and `Referer` headers.

### 8. Password hashing

- **Never store plaintext**, and don't **encrypt** passwords either: encryption can be reversed by anyone with the key. Store a one-way **hash**.
- **Not a fast hash** (MD5, SHA-1, SHA-256): GPUs try billions of fast hashes per second. Password hashes are deliberately **slow** and use a lot of memory.
- **Salt:** a random value per password, stored inside the hash string. Equal passwords get different hashes, and precomputed "rainbow tables" are useless. Libraries add it automatically.
- **Pepper (optional):** a secret added to every password, stored outside the database (vault, env). It only helps if the database leaks without the pepper; changing it later forces password resets.
- **The hash string records everything needed to verify it:**

  ```text
  $argon2id$v=19$m=65536,t=3,p=4$<salt>$<hash>
   algorithm  version  memory KiB, iterations, parallelism
  ```

| Algorithm | OWASP minimum settings | Use when | Notes |
|-----------|------------------------|----------|-------|
| **Argon2id** | m=19 MiB, t=2, p=1 (or m=46 MiB, t=1; m=12 MiB, t=3 ...) | new projects (first choice) | memory-hard: expensive for GPUs; RFC 9106 suggests 64 MiB, t=3, p=4 when 2 GiB isn't available |
| **scrypt** | N=2^17 (128 MiB), r=8, p=1 | Argon2id not available | memory-hard |
| **bcrypt** | cost ≥ 10 | existing systems | uses only the first **72 bytes** of the password; pre-hashing with SHA is risky ("password shucking") |
| **PBKDF2-HMAC-SHA256** | 600,000 iterations | FIPS-140 compliance required | not memory-hard, so cheaper for GPUs |

- **Work factor tradeoff:** slower is harder to crack, but each login costs server CPU and RAM. An attacker sending many logins can exhaust the server (a DoS). OWASP: hashing "should take less than one second".
- **Upgrading:** when the settings change, re-hash the password at the user's next successful login (`pwdlib`'s `verify_and_update`).
- **Timing attacks on login:** if an unknown email returns at once and a known one runs the slow hash, the response time reveals which emails exist. Verify against a **dummy hash** when the user doesn't exist (FastAPI docs do this).
- **Comparing secrets:** use a constant-time comparison (`secrets.compare_digest`, or the library's `verify`), never `==`.

### 9. Password rules (NIST SP 800-63B-4, OWASP)

- **Length:** at least **15** characters when the password is the only factor; at least **8** with MFA. Allow at least **64**.
- **No composition rules** ("one uppercase, one digit, one symbol"). They push people to `Password1!` and don't add real strength. Length matters more.
- **Allow every character:** spaces, Unicode (each code point counts as one character), and paste (for password managers). Never truncate silently.
- **Block common and breached passwords** (e.g. the Have I Been Pwned list) and say why one was rejected.
- **No forced periodic changes**; force a change only after evidence of compromise.
- **No password hints or security questions.**

### 10. Brute force, credential stuffing and login protection

| Attack | What it is |
|--------|------------|
| Brute force | many passwords against one account |
| Password spraying | one common password (`Summer2026!`) against many accounts |
| Credential stuffing | email/password pairs leaked from other sites, tried here |
| User enumeration | learning which emails have accounts, from different messages, status codes or timing |

| Defense | Stops | Tradeoff |
|---------|-------|----------|
| **MFA** | almost all password attacks | extra step for users; must handle lost devices |
| **Account lockout** (per account, after N failures) | brute force on one account | an attacker can lock real users out (DoS); the reset flow must still work |
| **Throttling / growing delays** | brute force, without a hard lock | slower for real users who mistype |
| **Rate limiting per IP** (`429 Too Many Requests`) | simple scripts | botnets and proxies rotate IPs; shared IPs (offices) hit the limit |
| **CAPTCHA after a few failures** | basic bots | annoys users; can be solved by services; accessibility |
| **Breached-password check** | credential stuffing with known passwords | an API call at signup/change |
| **Generic errors + equal timing** | user enumeration | less helpful messages for real users |
| **Monitoring and alerts** | slow, distributed attacks | needs logs and someone watching them |

- OWASP: none of these alone is enough; combine them ("defense in depth").
- Lockout counters belong to the **account**, not the IP, so rotating IPs doesn't reset them.
- NIST caps consecutive failures per account at **100** before the authenticator is disabled (lower limits are allowed).
- **Same message for every failure:** "Incorrect email or password", never "user not found" or "wrong password", and the same status code. Registration and password reset should not reveal whether an email exists either.

### 11. Authorization models

| Model | Decision based on | Example | Good for | Tradeoff |
|-------|-------------------|---------|----------|----------|
| **Ownership check** | is this resource yours? | a user may edit only their own profile | most CRUD apps | must be checked on every object route (IDOR) |
| **RBAC** (role-based) | the user's role | `admin` may delete any user | few, stable roles; simple admin panels | "role explosion" when every special case becomes a role; poor fit for per-object rules |
| **Permissions / scopes** | a list of allowed actions | `users:read`, `users:delete`; OAuth scopes in the token | APIs used by third parties; fine-grained admin | more to manage; scopes in a token are fixed until it expires |
| **ABAC** (attribute-based) | attributes of user, resource and context | managers may approve orders under 1000 in their region during work hours | complex, changing rules | harder to set up and test |
| **ReBAC** (relationship-based) | relations in a graph | editors of a project may edit its tasks (Google Docs sharing) | sharing, multi-tenant apps | needs a graph or a dedicated service (e.g. OpenFGA) |

- **Deny by default:** every route is protected unless it is explicitly public.
- **Check on every request**, on the server. "Developers must never rely on client-side access control checks" (OWASP). Hiding a button in the UI is not authorization.
- **Never trust client-provided roles:** the role comes from the database, not from the request body, a header or a query parameter. If the token carries a role, it is only as fresh as the token: reload the user for sensitive actions.
- **Mass assignment:** a `PATCH /users/me` body like `{"role": "admin"}` must be rejected or ignored. The update schema simply doesn't contain `role`.
- **IDOR** (insecure direct object reference): `GET /invoices/123` → change to `124`. Random UUIDs make guessing harder but are not access control; the ownership check is.
- **Least privilege:** give each user, service and database account only what it needs.
- Broken access control was the #1 risk in the OWASP Top 10 (2021).

### 12. Protecting routes in FastAPI

- Security is built from **dependencies**. A dependency reads the credentials, validates them and returns the user, or raises 401/403. Routes declare what they need.

| Class (`fastapi.security`) | Reads | Use for |
|----------------------------|-------|---------|
| `OAuth2PasswordBearer(tokenUrl=...)` | `Authorization: Bearer <token>`; adds the "Authorize" button to `/docs` | token login with a username/password form |
| `HTTPBearer` | `Authorization: Bearer <token>` | tokens obtained elsewhere |
| `APIKeyHeader` / `APIKeyCookie` / `APIKeyQuery` | a key in a header / cookie / query string | API keys (avoid the query string) |
| `HTTPBasic` | `Authorization: Basic ...` | internal tools |
| `OpenIdConnect`, `OAuth2AuthorizationCodeBearer` | tokens from an identity provider | SSO |

- They return 401 automatically when the header is missing. `auto_error=False` returns `None` instead, for optional login.
- **Layers of dependencies:** `get_current_user` (valid token → user) → `require_admin` (user → admin or 403). A route uses the strictest one it needs.
- **Protect many routes at once:** `APIRouter(dependencies=[Depends(get_current_user)])`.
- **Scopes:** `Security(get_current_user, scopes=["users:read"])` with `SecurityScopes`; useful for third-party APIs, "overkill" for many apps (FastAPI docs).
- **The OAuth2 password form:** `OAuth2PasswordRequestForm` reads `username` and `password` as **form data** (not JSON), as the OAuth2 "password grant" defines. RFC 9700 says this grant "MUST NOT be used" in OAuth, because it exposes the user's password to the client app. FastAPI only borrows the form for the API's own login: the password goes straight to the service that checks it, as with any login form. For logging in across apps, use an identity provider instead.
- FastAPI's tutorial uses **pwdlib** with Argon2 for hashing and **PyJWT** for tokens (it no longer uses passlib and python-jose).

### 13. CORS

- **Same-origin policy:** a page on `https://app.example.com` may send requests to `https://api.example.com`, but the browser won't let the page's JavaScript **read** the response, unless the API allows that origin with CORS headers.
- An **origin** is scheme + host + port. `http://localhost:5173` and `http://localhost:8000` are different origins.
- **Preflight:** for "non-simple" requests (JSON body, `Authorization` header, `PATCH`/`DELETE`) the browser first sends `OPTIONS` with `Access-Control-Request-Method` / `-Headers`, and sends the real request only if the answer allows it.
- **CORS is not access control.** It protects users' browsers from other websites; it doesn't protect the API. curl, Postman and scripts ignore it. Authentication and authorization still do the real work.

| Setting | Safe choice | Why |
|---------|-------------|-----|
| `allow_origins` | exact list from config: `["https://app.example.com"]` | `"*"` lets every website read the responses |
| `allow_credentials` | `False` with bearer tokens; `True` only for cookie auth with exact origins | credentials + any origin = any site acts as the logged-in user |
| `allow_methods` | only the methods used | smaller surface |
| `allow_headers` | only the headers needed (`Authorization`, `Content-Type`) | smaller surface |

- **Dangerous patterns:**
  - Reflecting whatever `Origin` arrives.
  - Trusting the `null` origin.
  - Matching origins with a loose regex: `example.com.evil.net` must not pass.
  - `allow_origins=["*"]` together with `allow_credentials=True`. Browsers refuse a literal `*` with credentials, but **Starlette then echoes the request's origin back**, so every website gets credentialed access. Checked in `starlette/middleware/cors.py`.
- A bearer token in the `Authorization` header is not sent automatically by the browser, so CORS mistakes are less dangerous than with cookies, but the list should still be exact.

### 14. Secrets and configuration

- **Secrets:** signing keys, database passwords, API keys, OAuth client secrets. Configuration that isn't secret: app name, allowed origins, token lifetime.

| Where | Pros | Cons | Use for |
|-------|------|------|---------|
| Hard-coded in code | none | leaks with the repo, forever (git history) | never |
| `.env` file (git-ignored) | easy for local development | a plain file on disk; easy to commit by mistake | local development |
| Environment variables | standard (12-factor), no file | visible in process listings, crash dumps and child processes (OWASP) | containers, CI |
| Mounted secret files (Docker/Kubernetes secrets) | not in the environment; managed by the platform | platform-specific | production containers |
| Secret manager (Vault, AWS Secrets Manager, ...) | access control, audit log, rotation | another service to run and pay for | production |

- **Fail fast:** a required secret has no default; the app refuses to start without it. A default secret in code ends up in production.
- Commit `.env.example` with placeholders, never `.env`. Scan commits for secrets (`gitleaks`, `detect-secrets`, GitHub secret scanning).
- `pydantic.SecretStr` hides the value in `repr()`, logs and tracebacks (`**********`); read it with `.get_secret_value()`.
- **Rotation:** change secrets on a schedule matching their risk, and **at once** after a suspected leak. Rotating the JWT key logs everyone out (unless old keys are kept for a while, identified by `kid`).
- A leaked secret stays in git history even after it is deleted from the files: rotate it.

### 15. Input validation and sanitization

- **Validate on the server**, always. Client-side checks are only for user feedback.
- **Allow-list** (what is accepted) beats deny-list (what is blocked). Pydantic types, lengths, patterns and `Literal`/`Enum` are allow-lists.
- **Syntactic** validation checks the format (an email, a UUID); **semantic** validation checks it makes sense (end date after start date, the project belongs to the user).
- **Reject extra fields** on sensitive bodies (`ConfigDict(extra="forbid")`), so `{"role": "admin"}` can't sneak in.
- **Limit sizes:** maximum lengths on strings, body size limits, pagination limits.
- **Sanitization vs output encoding:** for XSS, encode on output in the right context (the frontend framework does this for text). Use a maintained HTML sanitizer only when users may submit HTML. Validation alone is not an XSS defense.

### 16. SQL injection

Untrusted input becomes part of the SQL text:

```python
# Vulnerable: email = "x' OR '1'='1" returns every user
db.execute(text(f"SELECT * FROM users WHERE email = '{email}'"))

# Safe: the value is sent separately from the SQL (a bound parameter)
db.execute(text("SELECT * FROM users WHERE email = :email"), {"email": email})
db.scalars(select(User).where(User.email == email))  # the ORM binds parameters too
```

- **Parameterized queries** are the main defense. The SQLAlchemy ORM and `text()` with `:name` parameters do this.
- Identifiers (column names in `ORDER BY`, table names) can't be parameters: map user choices to an **allow-list** (`{"newest": User.created_at.desc()}`).
- Manual escaping is "strongly discouraged" (OWASP).
- **Least privilege:** the app's database user shouldn't be a superuser or own the schema, so an injection can do less damage.

### 17. Security headers for an API

| Header | Value | Purpose |
|--------|-------|---------|
| `Strict-Transport-Security` | `max-age=63072000; includeSubDomains` | browsers use HTTPS only (send it only over HTTPS) |
| `X-Content-Type-Options` | `nosniff` | browsers don't guess the content type |
| `Cache-Control` | `no-store` | responses with tokens or personal data aren't cached (required for token responses by OAuth 2.0) |
| `Content-Security-Policy` | `frame-ancestors 'none'` (API); `default-src 'none'` if HTML could be returned | no framing, no scripts |
| `X-Frame-Options` | `DENY` | older browsers' version of `frame-ancestors` |
| `Referrer-Policy` | `no-referrer` | URLs aren't leaked to other sites |
| `Server`, `X-Powered-By` | remove | don't advertise software versions |
| `X-XSS-Protection` | don't set (or `0`) | deprecated; caused problems |

Many of these matter mostly for HTML pages; for a JSON API, `Cache-Control`, `nosniff`, HSTS and `frame-ancestors` are the important ones. Usually a reverse proxy (Nginx, Traefik) or a small middleware adds them.

### 18. Error handling and information leakage

- **Generic messages to the client, details in the server log.** No stack traces, SQL, file paths, library versions or constraint names in responses.
- **The same response for every login failure** (status, body and roughly the same time).
- **Unhandled exceptions** become a plain `500 {"detail": "Internal Server Error"}`. Never run with debug pages in production.
- **422 responses echo the input.** FastAPI's validation errors include an `input` field with the value that failed, so a too-short **password** would be sent back in the response (and possibly logged by a proxy). Remove `input` from validation errors on endpoints that take secrets.
- **Response models** are allow-lists: `UserRead` has no `password_hash`, so it can never be returned by accident.
- Use 404 instead of 403 when revealing that a resource exists is itself a leak.

### 19. Logging and audit trails

**Log** (OWASP Logging Cheat Sheet):

- authentication successes and failures;
- authorization failures (403);
- input validation failures;
- account and privilege changes (role changes, deletions, password changes);
- admin actions;
- application errors;
- startup and shutdown.

**Never log:**

- passwords;
- session IDs and access/refresh tokens (log a hash or the `jti` if needed);
- the `Authorization` header;
- secrets, keys and connection strings;
- full request bodies of auth endpoints;
- card data.

Personal data (emails, names) only when needed, masked or hashed.

**Every audit record answers *when, where, who, what*:**

- timestamp;
- service and endpoint;
- user id and client IP;
- action, target and result.

```text
2026-12-10T09:12:03Z INFO audit login_failed ip=203.0.113.7
2026-12-10T09:12:09Z INFO audit login_ok user=0193b6... ip=203.0.113.7
2026-12-10T09:15:40Z INFO audit role_changed user=0193b6... target=0193c1... role=admin
```

- **Log injection:** user input with newlines can forge log lines. Use structured logs (JSON) or strip CR/LF, and limit length.
- Protect logs (access control, retention) and send them somewhere central where alerts can watch failures and lockouts.

### 20. HTTPS

- Everything that carries a password, a token or a cookie must use **HTTPS**; otherwise anyone on the network can read it. OAuth2 and JWT assume HTTPS: "it expects you to have your application served with HTTPS" (FastAPI docs).
- TLS **1.3** by default, 1.2 for compatibility; TLS 1.0/1.1 are deprecated (RFC 8996) and must be off.
- **HSTS** makes browsers refuse plain HTTP for the site.
- An API should **reject** plain HTTP, not redirect it: the request (with its token) was already sent in clear text.
- In development the API runs on `http://localhost`; in production TLS usually ends at a reverse proxy or load balancer (Traefik, Nginx, a cloud load balancer with Let's Encrypt certificates).

### 21. Common authentication vulnerabilities

| Vulnerability | What goes wrong | Fix |
|---------------|-----------------|-----|
| Plaintext or fast-hashed passwords | one database leak reveals every password | Argon2id / bcrypt with a salt |
| Weak or default JWT secret (`"secret"`, a value copied from a tutorial) | attackers brute-force it offline and forge tokens | ≥ 256 random bits from env, no default |
| Missing expiry | a stolen token works forever | `exp` on every token, required when decoding |
| Accepting `alg: none` or the token's own `alg` | unsigned or forged tokens pass | fixed `algorithms=[...]` on decode |
| Tokens in `localStorage` | stolen by any XSS | HttpOnly cookie or memory + refresh cookie |
| Tokens in URLs | leaked in logs, history, Referer | `Authorization` header |
| `allow_origins=["*"]` (with credentials) | any website can call the API as the user | exact origin list |
| Trusting client-provided roles | `{"role": "admin"}` in a body or header grants admin | role from the database; schemas without `role` |
| Missing object-level checks (IDOR) | change an id in the URL, see others' data | ownership/role check on every object |
| Different login errors or timing | reveals which emails are registered | one generic message, dummy hash |
| No rate limiting or lockout | unlimited password guessing | throttling, lockout, MFA, monitoring |
| Verbose errors | stack traces and SQL tell attackers the internals | generic messages, details in logs |
| Secrets in git | anyone with the repo has them | env vars / secret manager, scanning, rotation |
| No logout / revocation | stolen tokens can't be stopped | short tokens, refresh token revocation, deny list |

### 22. Choosing an approach by use case

| Situation | Recommended |
|-----------|-------------|
| Server-rendered web app, one domain | server-side session in an HttpOnly, Secure, SameSite cookie + CSRF protection |
| SPA on the same site as the API | session cookie or BFF; or short access token in memory + refresh token in an HttpOnly cookie |
| SPA on another domain | an identity provider (OIDC, authorization code + PKCE) or a BFF; exact CORS origins |
| Mobile app | short access token + rotating refresh token in Keychain/Keystore |
| Service to service | OAuth 2.0 client credentials, mTLS, or scoped API keys |
| Third-party developers using your API | OAuth 2.0 with scopes, or API keys with rate limits |
| Internal admin tool | company SSO (OIDC) + MFA + RBAC |
| Learning project / this assignment | password login + short JWT access token + RBAC, all on the server |

## Resources

Assignment docs:

- [OWASP Authentication Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html)
- [OWASP Authorization Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html)
- [OWASP Password Storage Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)
- [FastAPI: Security](https://fastapi.tiangolo.com/tutorial/security/) ([OAuth2 with Password, JWT and hashing](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/))
- [jwt.io Introduction](https://jwt.io/introduction)

Also read:

- OWASP cheat sheets:
  - [Session Management](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html)
  - [JSON Web Token](https://cheatsheetseries.owasp.org/cheatsheets/JSON_Web_Token_Cheat_Sheet.html)
  - [REST Security](https://cheatsheetseries.owasp.org/cheatsheets/REST_Security_Cheat_Sheet.html)
  - [Credential Stuffing Prevention](https://cheatsheetseries.owasp.org/cheatsheets/Credential_Stuffing_Prevention_Cheat_Sheet.html)
  - [Secrets Management](https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html)
  - [Logging](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html)
  - [Error Handling](https://cheatsheetseries.owasp.org/cheatsheets/Error_Handling_Cheat_Sheet.html)
  - [HTTP Headers](https://cheatsheetseries.owasp.org/cheatsheets/HTTP_Headers_Cheat_Sheet.html)
  - [SQL Injection Prevention](https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html)
  - [Input Validation](https://cheatsheetseries.owasp.org/cheatsheets/Input_Validation_Cheat_Sheet.html)
  - [HTML5 Security](https://cheatsheetseries.owasp.org/cheatsheets/HTML5_Security_Cheat_Sheet.html)
- [MDN: Cross-Origin Resource Sharing (CORS)](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/CORS)
- [RFC 7519: JSON Web Token](https://www.rfc-editor.org/rfc/rfc7519) and [RFC 6750: Bearer Token Usage](https://www.rfc-editor.org/rfc/rfc6750) (not published as PDFs)

PDFs in [`docs/`](docs/):

| File | Contents |
|------|----------|
| `nist-sp-800-63b-4-authentication.pdf` | NIST SP 800-63B-4: password rules, rate limiting, reauthentication |
| `rfc8725-jwt-best-current-practices.pdf` | RFC 8725: how to validate JWTs safely |
| `rfc9700-oauth2-security-best-current-practice.pdf` | RFC 9700: OAuth 2.0 security (refresh tokens, sender-constrained tokens) |
| `rfc9106-argon2.pdf` | RFC 9106: Argon2 and its recommended parameters |

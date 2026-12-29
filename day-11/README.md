# Day 11: Next.js Forms & State

A small **User Admin** frontend for the FastAPI user API from Day 7. It runs against the version in `day-9/`, which is the same API after the Day 8 refactor and the Day 9 tests. An admin logs in, creates users through a validated form, browses the users page by page, and promotes or demotes users with an optimistic toggle. Every piece of data comes from the real backend and PostgreSQL. Nothing is mocked.

![Users page with a server validation error](docs/users-page.png)

The code is small: 6 files in `lib/`, 12 pages and components in `app/`, and `proxy.ts`. This README explains **why** each piece is where it is. Most of the examples, log lines and results below were captured from real runs, not written from memory.

## Contents

- [Run it](#run-it)
- [Tour](#tour)
- [Project structure](#project-structure)
- [Assignment checklist](#assignment-checklist)
- [The APIs at a glance](#the-apis-at-a-glance)
- **Part 1: Connecting Next.js to FastAPI**
  1. [The architecture: Next.js in front of the API](#1-the-architecture-nextjs-in-front-of-the-api)
  2. [Configuration: two API URLs](#2-configuration-two-api-urls)
  3. [The data-access layer](#3-the-data-access-layer)
  4. [Logging in, logging out, expired sessions](#4-logging-in-logging-out-expired-sessions)
- **Part 2: State, and where logic belongs**
  5. [Four kinds of state](#5-four-kinds-of-state)
  6. [React's state rules, applied](#6-reacts-state-rules-applied)
  7. [Where each piece of logic lives](#7-where-each-piece-of-logic-lives)
- **Part 3: Forms**
  8. [Life of a "Create user" submission](#8-life-of-a-create-user-submission)
  9. [Three layers of validation](#9-three-layers-of-validation)
  10. [Keeping input after an error, but never the password](#10-keeping-input-after-an-error-but-never-the-password)
  11. [Every loading, success and error state](#11-every-loading-success-and-error-state)
  12. [Progressive enhancement, and where streaming breaks it](#12-progressive-enhancement-and-where-streaming-breaks-it)
- **Part 4: Mutations, sync and fetching**
  13. [Server Actions vs direct API calls](#13-server-actions-vs-direct-api-calls)
  14. [Keeping server state and UI in sync](#14-keeping-server-state-and-ui-in-sync)
  15. [Optimistic updates](#15-optimistic-updates)
  16. [Server-side vs client-side data fetching](#16-server-side-vs-client-side-data-fetching)
- **Part 5: Errors, logs and security**
  17. [Expected vs unexpected errors](#17-expected-vs-unexpected-errors)
  18. [What the logs show](#18-what-the-logs-show)
  19. [Security notes](#19-security-notes)
  20. [Errors you may hit (reproduced)](#20-errors-you-may-hit-reproduced)
- [Hands-on results](#hands-on-results)
- [Resources](#resources)

## Run it

**1. Backend** (`day-9/`). PostgreSQL has to be running (`sudo docker start postgres`, see Day 3). The browser calls the API's `/health` directly, so the Next.js origin must be in the CORS allowlist. In `day-9/.env`:

```bash
CORS_ORIGINS=["http://localhost:5173","http://localhost:3000"]
```

```bash
cd day-9
uv run fastapi dev                 # http://localhost:8000, docs at /docs
```

**2. An admin account.** The user list is admin-only, and the first admin can't be created through the API (Day 7). Register a user (with `curl` as below, or in `/docs`), then promote it:

```bash
curl -X POST localhost:8000/api/v1/auth/register -H 'Content-Type: application/json' \
  -d '{"email":"you@example.com","username":"you","full_name":"Your Name","password":"at least fifteen characters"}'
uv run python -m app.make_admin you@example.com
```

**3. Frontend** (`day-11/`):

```bash
cd day-11
cp .env.example .env.local         # both URLs default to http://localhost:8000
npm install
npm run dev                        # http://localhost:3000
```

Open `http://localhost:3000`, not `http://127.0.0.1:3000`: in dev, Next.js blocks its own scripts for any other host name, and the page never becomes interactive ([§20](#20-errors-you-may-hit-reproduced)). If the badge says "API offline" or a form says "The API is not reachable.", the same section lists the cause and the fix.

| Script | What it does |
| --- | --- |
| `npm run dev` | dev server with Turbopack, request and fetch logs |
| `npm run build` / `npm start` | production build / server |
| `npm run lint` | ESLint (`eslint-config-next`) |
| `npm run typecheck` | `next typegen` (route types for `PageProps`) and `tsc --noEmit` |

**Versions:** Next.js **16.5.3** (the newest patch, released 17 Dec 2026), React 19.3.1, Tailwind 4.3.3 and TypeScript 5. `npm audit` reports 0 vulnerabilities. Day 10 explains why the project is on 16.5.x and not the 16.3.x named in the Day 10 task.

## Tour

| URL | What you can do | Next.js / React concept |
| --- | --- | --- |
| `/` | redirects to `/users` | `redirect()` in a Server Component, prerendered as a static redirect |
| `/login` | log in with an account from the API; the wrong password shows the API's message | Server Action + `useActionState`, httpOnly cookie |
| `/users` | list users (10 per page, `?page=2`), create a user, toggle roles, log out | Server Component data fetching, `useActionState`, `useFormStatus`, `useOptimistic`, `refresh()` |
| `/users` as a member | "Admins only" page | authorization in the data-access layer, not in the UI |
| `/users` without a cookie | 307 redirect to `/login` | `proxy.ts` (optimistic check) |
| `/users` with a token FastAPI refuses | redirect to `/login?expired=1` with a notice | `redirect()` from the data-access layer |
| submit or toggle after the cookie expired | the action redirects to `/login` | `redirect()` inside a Server Action |
| `/users` with the API down | error panel with an error ID and **Try again** | `error.tsx` with `retry` |
| header badge | "API online / offline", checked every 10 s from the browser | client-side fetch, CORS |

## Project structure

```text
day-11/
├── proxy.ts                    page load without a session cookie → 307 to /login
├── next.config.ts              fetch logs with full URLs, no AGENTS.md
├── .env.example                API_URL (server) and NEXT_PUBLIC_API_URL (browser)
├── lib/
│   ├── types.ts                User, Role, Token, NewUser: the shapes FastAPI sends
│   ├── session.ts              server-only: read/write/delete the httpOnly "session" cookie
│   ├── api.ts                  server-only: fetch wrapper, ApiError, one function per endpoint
│   ├── auth.ts                 server-only: getCurrentUser() → user, or redirect to /login
│   ├── actions.ts              "use server": login, logout, createUser, changeRole
│   └── log.ts                  one-line structured logs: [app] event key=value
├── app/
│   ├── layout.tsx              header with the API status badge
│   ├── page.tsx                redirect("/users")
│   ├── login/page.tsx          Server Component, reads ?expired
│   ├── users/
│   │   ├── page.tsx            Server Component: current user, list, pager, form, toggles
│   │   ├── loading.tsx         skeleton while the API answers
│   │   └── error.tsx           "use client" error boundary with retry
│   └── ui/
│       ├── login-form.tsx      "use client": useActionState(login)
│       ├── create-user-form.tsx "use client": useActionState(createUser), show-password state
│       ├── role-toggle.tsx     "use client": useOptimistic + useTransition
│       ├── submit-button.tsx   "use client": useFormStatus
│       ├── api-status.tsx      "use client": polls FastAPI /health from the browser
│       └── field.tsx           label + input + error text (no hooks, works anywhere)
└── docs/                       screenshots
```

## Assignment checklist

| Task | Where |
| --- | --- |
| Connect to the Day 7 FastAPI backend, configure the base URL | `.env.example`, `lib/api.ts` ([§2](#2-configuration-two-api-urls), [§3](#3-the-data-access-layer)) |
| Clean data-fetching and mutation helpers | `api.login / register / me / listUsers / setRole` in `lib/api.ts` |
| User creation form | `app/ui/create-user-form.tsx` + `createUser` in `lib/actions.ts` ([§8](#8-life-of-a-create-user-submission)) |
| List view that fetches and displays users | `app/users/page.tsx` ([§16](#16-server-side-vs-client-side-data-fetching)) |
| Loading, success, validation and error states | [§11](#11-every-loading-success-and-error-state) lists every state and the file it lives in |
| Field-level and server validation errors | FastAPI's 422 mapped to fields ([§9](#9-three-layers-of-validation)) |
| Keep UI state in sync with server state | `refresh()` in the same response ([§14](#14-keeping-server-state-and-ui-in-sync)), optimistic toggle ([§15](#15-optimistic-updates)) |
| Client state only where interactivity needs it | 5 small client components ([§7](#7-where-each-piece-of-logic-lives)) |
| Explain UI vs server vs form state | [§5](#5-four-kinds-of-state) |
| Explain where logic belongs and why not all client-side | [§7](#7-where-each-piece-of-logic-lives), [§13](#13-server-actions-vs-direct-api-calls) |

## The APIs at a glance

Every Next.js and React API the app uses, in one place. The numbered sections explain each one in context.

| API | From | Runs | What it does in this app | More |
| --- | --- | --- | --- | --- |
| Server Component (the default for every file in `app/`) | - | server | `app/users/page.tsx` awaits FastAPI and renders the table to HTML | [§7](#7-where-each-piece-of-logic-lives), [§16](#16-server-side-vs-client-side-data-fetching) |
| `"use client"` | directive | browser (plus once on the server for the first HTML) | marks the 5 interactive components and `error.tsx` | [§7](#7-where-each-piece-of-logic-lives) |
| `"use server"` | directive | server | marks `lib/actions.ts`; each export becomes a Server Action the browser calls with a POST | [§8](#8-life-of-a-create-user-submission), [§13](#13-server-actions-vs-direct-api-calls) |
| `useActionState(action, initialState)` | `react` | browser | runs a Server Action from a `<form>` and keeps what it returned: errors, typed values, message | [§8](#8-life-of-a-create-user-submission), [§10](#10-keeping-input-after-an-error-but-never-the-password) |
| `useFormStatus()` | `react-dom` | browser | tells a component *inside* a form whether that form is submitting | [§11](#11-every-loading-success-and-error-state) |
| `useOptimistic(value)` | `react` | browser | shows a temporary value while a transition runs, then falls back to the real one | [§15](#15-optimistic-updates) |
| `useTransition()` | `react` | browser | runs the role change as a transition and reports `isPending` | [§15](#15-optimistic-updates) |
| `useState`, `useEffect` | `react` | browser | "Show password", a toggle's error, the API badge's polling | [§5](#5-four-kinds-of-state), [§16](#16-server-side-vs-client-side-data-fetching) |
| `cache(fn)` | `react` | server | `getCurrentUser()` asks FastAPI once per render, however many components call it | [§3](#3-the-data-access-layer) |
| `cookies()` | `next/headers` | server | reads, sets and deletes the httpOnly `session` cookie | [§4](#4-logging-in-logging-out-expired-sessions) |
| `redirect(url)` | `next/navigation` | server | sends the user to `/login` or `/users`; it throws, so it must stay outside `try` | [§4](#4-logging-in-logging-out-expired-sessions), [§17](#17-expected-vs-unexpected-errors) |
| `refresh()` | `next/cache` | server, actions only | re-renders the current page inside the action's response | [§14](#14-keeping-server-state-and-ui-in-sync) |
| `proxy.ts` | file convention | server, before rendering | sends page loads without a cookie to `/login` with a real 307 | [§4](#4-logging-in-logging-out-expired-sessions) |
| `loading.tsx` / `error.tsx` | file conventions | server / browser | skeleton while FastAPI answers / error panel with `retry()` | [§11](#11-every-loading-success-and-error-state), [§17](#17-expected-vs-unexpected-errors) |
| `import "server-only"` | built into Next.js, nothing to install | build | turns "a Client Component imports this file" into a build error | [§3](#3-the-data-access-layer) |
| `PageProps<"/users">`, `LayoutProps<"/">` | global types made by `next typegen` | type check | typed `searchParams` and `children`, checked against the real routes | - |

---

# Part 1: Connecting Next.js to FastAPI

## 1. The architecture: Next.js in front of the API

```text
                 (1) pages and Server Action POSTs, with the session cookie
  ┌─────────┐ ─────────────────────────────────────────────▶ ┌────────────────┐  (2) fetch + "Authorization: Bearer"  ┌─────────┐    ┌────────────┐
  │ Browser │                                                │ Next.js server │ ────────────────────────────────────▶ │ FastAPI │ ─▶ │ PostgreSQL │
  └─────────┘ ◀───────────────────────────────────────────── └────────────────┘ ◀──────────────────────────────────── └─────────┘    └────────────┘
       │          HTML / RSC payload, never the token                                     JSON                         ▲
       └───────────────────────────── (3) GET /health only, directly, allowed by CORS ─────────────────────────────────┘
```

1. The browser only talks to Next.js. Pages are rendered on the Next.js server; form submissions are Server Action POSTs to the same origin.
2. The Next.js server is the one that calls FastAPI, server to server. It reads the JWT from an httpOnly cookie and puts it in the `Authorization` header, the way the Day 7 API expects.
3. One public, harmless request, the health check, goes straight from the browser to FastAPI, as an example of a direct client-side call ([§13](#13-server-actions-vs-direct-api-calls)).

This is the **backend-for-frontend** pattern. The FastAPI app didn't change at all. It still checks the token, the role and every field itself. Next.js adds a layer in front of it that keeps the token out of the browser and turns API responses into UI.

**Where to keep the token:**

| Option | Readable by page JavaScript? | Sent automatically? | Used here |
| --- | --- | --- | --- |
| `localStorage` + `fetch` from the browser | yes: any XSS bug can steal it | no, code adds the header | no |
| A normal cookie | yes (`document.cookie`) | yes | no |
| **httpOnly cookie, read by the Next.js server** | **no** | yes, to Next.js only | **yes** |

The browser test checks both: the cookie is `httpOnly` with `SameSite=Lax`, and `document.cookie` doesn't contain it.

## 2. Configuration: two API URLs

```bash
API_URL=http://localhost:8000              # lib/api.ts, server only
NEXT_PUBLIC_API_URL=http://localhost:8000  # app/ui/api-status.tsx, browser
```

They look the same here, but they are different things:

| | `API_URL` | `NEXT_PUBLIC_API_URL` |
| --- | --- | --- |
| Read by | the Next.js server (`lib/api.ts`) | browser code (`api-status.tsx`) |
| When it's read | at request time, from the server's environment | at **build time**; the value is pasted into the JavaScript bundle |
| Can point to | an internal address only the server reaches (`http://api:8000` in Docker) | an address the user's browser can reach |
| In the browser bundle? | never | yes, as a literal string |
| Changing it | restart the server | **rebuild** the app |

This was checked on the production build. With `NEXT_PUBLIC_API_URL` set during `next build`, the client chunk contains the literal:

```text
ction b(){try{let b=await fetch("http://localhost:8000/health",{cache:"no-
```

Without it set at build time, the bundle kept a lookup that is empty in the browser, so the code's default (`?? "http://localhost:8000"`) was used. Searching `.next/static` for `api/v1`, `Bearer`, `auth/register` and `access_token` found nothing: the data-access code never reaches the browser.

The `/api/v1` prefix is added in code (`lib/api.ts`), the same way the backend defines `API_V1_PREFIX` in code: the environment variable only says *where* the API is, not which version the frontend speaks.

Both variables have a default (`http://localhost:8000`) in the code, so the app runs without `.env.local`. `.env*` files are git-ignored except `.env.example`, which holds no secrets.

**`next.config.ts`** has three settings:

| Setting | Why |
| --- | --- |
| `logging.fetches.fullUrl: true` | the dev log lists every server-side `fetch` with its full URL, so the calls to FastAPI are visible ([§18](#18-what-the-logs-show)) |
| `agentRules: false`, `experimental.agentUpgrade: false` | by default `next dev` writes and updates an `AGENTS.md` file with instructions for AI coding agents; these turn that off, as on Day 10 |
| `turbopack.rules["*.css"]` | runs Tailwind's Turbopack loader on CSS files, the same as Day 10 |

## 3. The data-access layer

The Next.js docs recommend a **Data Access Layer** (DAL): one server-only place that talks to the data source and checks who is asking. Here it is three small files, and each starts with `import "server-only"`. That import makes the build fail if a Client Component ever imports them (Day 10 reproduced that error).

| File | Job |
| --- | --- |
| `lib/session.ts` | the only code that touches the cookie: `getToken`, `saveToken`, `deleteToken` |
| `lib/api.ts` | the only code that calls FastAPI: one `request()` function plus one small function per endpoint |
| `lib/auth.ts` | `getCurrentUser()`: who is logged in, or a redirect to `/login` |

**`request()` in `lib/api.ts`** does the same five things for every call:

1. Adds `Authorization: Bearer <token>` when there is a session cookie.
2. Sets `cache: "no-store"`. User data is personal and changes often, so Next.js must never cache it or share it between users. The dev log confirms each call with `(cache skip) … Cache skipped reason: (cache: no-store)`.
3. Sets a 5-second timeout (`AbortSignal.timeout(5000)`), so a stuck backend can't hang the page forever.
4. Turns every failure into one error type, `ApiError(status, message, fieldErrors)`:

   | What happened | `ApiError` |
   | --- | --- |
   | connection refused, DNS failure | `503` "The API is not reachable." |
   | no answer within 5 s | `503` "The API took too long to answer." |
   | `{"detail": "Email already registered"}` (the Day 7 error format) | that status, that message |
   | `{"detail": [ … ]}` (FastAPI's 422 list) | `422`, plus one message per field (below) |

5. Logs failures without bodies, tokens or passwords: `[app] api_failed method="POST" path="/auth/register" status=409`.

**Mapping a 422 to fields.** This is FastAPI's real answer to a bad registration, shortened (each item also has a `ctx` key). The Day 7 handler already removes the `input` key so the rejected password is never echoed:

```json
{
  "detail": [
    { "type": "value_error", "loc": ["body", "email"],
      "msg": "value is not a valid email address: The part after the @-sign is not valid. It should have a period." },
    { "type": "string_too_short", "loc": ["body", "username"], "msg": "String should have at least 3 characters" },
    { "type": "string_too_short", "loc": ["body", "password"], "msg": "String should have at least 15 characters" }
  ]
}
```

The last part of `loc` is the field name, and the form's inputs use the same names (`email`, `username`, `full_name`, `password`). So the mapping is one loop:

```ts
for (const issue of detail as ValidationIssue[]) {
  fieldErrors[String(issue.loc.at(-1))] ??= issue.msg;
}
```

**One function per endpoint** keeps the details in one place. One example is the login endpoint, which takes OAuth2 *form data* and calls the email `username`:

```ts
login: (email, password) =>
  request<Token>("/auth/login", { method: "POST", body: new URLSearchParams({ username: email, password }) }),
```

`setRole` puts the user id into the path with `encodeURIComponent`, because the id comes from the browser ([§19](#19-security-notes)).

**The Day 7 endpoints this app uses:**

| Helper | Request | FastAPI requires | Called from |
| --- | --- | --- | --- |
| `api.login(email, password)` | `POST /api/v1/auth/login`, form data `username` + `password` | nothing (public) | `login` action |
| `api.register(user)` | `POST /api/v1/auth/register`, JSON | nothing (public) | `createUser` action |
| `api.me()` | `GET /api/v1/users/me` | a valid token | `getCurrentUser()` |
| `api.listUsers(skip, limit)` | `GET /api/v1/users?skip=&limit=` (`limit` ≤ 100) | an admin's token | `app/users/page.tsx` |
| `api.setRole(id, role)` | `PATCH /api/v1/users/{id}/role`, JSON `{"role": ...}` | an admin's token, and not your own id | `changeRole` action |
| none (browser `fetch`) | `GET /health` (no `/api/v1`) | nothing (public) | `api-status.tsx` |

Registration is public in the Day 7 API: anyone can sign themselves up. So the "Only admins can create users" check in `createUser` is this app's own rule for its admin screen, not a security boundary. Someone who wants an account can call `/auth/register` directly and get a *member* account, which is what Day 7 intends. Listing users and changing roles are protected by FastAPI itself.

**`getCurrentUser()`** in `lib/auth.ts` is wrapped in React's `cache()`. Within one server render, any number of components can call it and FastAPI is asked once:

```ts
export const getCurrentUser = cache(async () => {
  if (!(await getToken())) redirect("/login");
  try {
    return await api.me();
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) redirect("/login?expired=1");
    throw error;
  }
});
```

Anything except a 401 (API down, a 500) is re-thrown. The caller decides: a page lets it reach `error.tsx`, and an action turns it into a message ([§17](#17-expected-vs-unexpected-errors)).

## 4. Logging in, logging out, expired sessions

**Login** (`login` in `lib/actions.ts`):

1. The form posts `email` and `password` to the Server Action.
2. The action calls `POST /api/v1/auth/login`. FastAPI checks the Argon2 hash and returns `{access_token, token_type, expires_in: 1800}`.
3. `saveToken` stores the JWT in the `session` cookie with the options the Next.js auth guide recommends:

   | Option | Value | Why |
   | --- | --- | --- |
   | `httpOnly` | `true` | page JavaScript can't read it |
   | `secure` | `true` in production | only sent over HTTPS (browsers allow it on `http://localhost`) |
   | `sameSite` | `"lax"` | not sent with cross-site POSTs, a CSRF defence |
   | `maxAge` | `expires_in` (1800 s) | the cookie disappears when the token expires; the test measured 30 minutes |
   | `path` | `"/"` | sent with every page |

4. `redirect("/users")`. It is called **after** the `try/catch`. `redirect()` works by throwing a special error, and a `catch` around it would swallow it. Day 10 reproduced exactly that mistake.

A wrong password returns `{ email, error: "Incorrect email or password" }`: the API's own message, which is deliberately the same for an unknown email (Day 7). The form keeps the email and clears the password.

**Logout** deletes the cookie and redirects. It's a plain `<form action={logout}>` in a Server Component, so it needs no client JavaScript.

**When the token stops working.** The cookie's `maxAge` is the token's lifetime, so after 30 minutes the browser drops the cookie at about the moment the token expires, and the Proxy sends the next page load to `/login`. `?expired=1` covers the other cases, where the cookie is still there but FastAPI answers `/users/me` with 401:

- the user was deleted (tested: a user logged in, an admin deleted them through the API, and their still-valid token sent `/users` to `/login?expired=1`);
- the backend's `JWT_SECRET_KEY` changed, which invalidates every token at once;
- the cookie was edited (tested with `session=not-a-jwt`; FastAPI logs `WARNING app.audit invalid_token reason=DecodeError ip=127.0.0.1`).

`getCurrentUser` redirects to `/login?expired=1`, and the login page shows "Your session has expired. Please log in again."

**`proxy.ts`: the quick check before rendering.** Without it, `/users` with no cookie returned **200** and a client-side redirect. That's the streaming rule from Day 10: `loading.tsx` had already sent the skeleton with status 200 before `getCurrentUser` could redirect. The Proxy runs before any rendering, so it can still send a real redirect:

```ts
export function proxy(request: NextRequest) {
  if (request.method === "GET" && !request.cookies.has("session")) {
    return NextResponse.redirect(new URL("/login", request.url));
  }
}
export const config = { matcher: "/users/:path*" };
```

```text
$ curl -s -o /dev/null -w "%{http_code} -> %{redirect_url}" localhost:3000/users
307 -> http://localhost:3000/login
```

**Why only `GET`.** A Server Action is sent as a `POST` to the page's own URL, so the matcher catches actions too. The first version redirected them as well, and a review test found the result. An admin leaves the tab open for more than 30 minutes, the cookie expires, and they click **Create user**. The Proxy answered the action's POST with a 307 to the login page. The client expects an action result, not a redirect to an HTML page, so it threw, and the whole page was replaced by the error panel:

```text
[browser] Users page failed: Error: An unexpected response was received from the server. (app/users/error.tsx:9:13)
```

Now POSTs go through. The action runs, `getCurrentUser()` finds no cookie and calls `redirect("/login")`, and Next.js sends that back in a form the client understands (`x-action-redirect: /login;push`). The browser lands on the login page. The dev log shows that nothing reached FastAPI:

```text
 POST /users 200 in 39ms (next.js: 3ms, proxy.ts: 3ms, application-code: 33ms)
  └─ ƒ createUser({}, {}) in 2ms lib/actions.ts
 GET /login 200 in 26ms (next.js: 0.7ms, application-code: 25ms)
```

Letting POSTs past the Proxy costs nothing in security, because the Proxy was never the check. Both actions that change data (`createUser`, `changeRole`) ask `getCurrentUser()` first, and FastAPI checks the token again. `login` and `logout` need no session. The Proxy docs say the same: always verify auth inside each Server Function, rather than relying on the Proxy alone.

| | `proxy.ts` | `getCurrentUser()` (DAL) |
| --- | --- | --- |
| Checks | a cookie **exists**, on page loads (`GET`) | FastAPI **accepts** the token (signature, expiry, user still exists) |
| Cost | no network call | one API call |
| Can be fooled by | any cookie named `session` | nothing; FastAPI decides |
| Role | fast redirect, real 307, no skeleton flash | the actual security check, for pages and actions |

The docs call the Proxy an *optimistic* check and warn that it must never be the only one. The expired-token test shows why: a fake cookie passes the Proxy, and the DAL catches it.

---

# Part 2: State, and where logic belongs

## 5. Four kinds of state

| Kind | In this app | Lives in | Owned by | Changes when |
| --- | --- | --- | --- | --- |
| **Server state** | the users, their roles, the current user | PostgreSQL, behind FastAPI | the backend | a mutation succeeds |
| **Form state** | field errors, the typed values, the success message, "Creating..." | React, per form, produced by the Server Action | the form | a submission finishes |
| **UI state** | "Show password", the optimistic role, a toggle's error, the API badge | `useState` / `useOptimistic` in one component | that component | the user interacts |
| **URL state** | `?page=2`, `?expired=1` | the address bar | the router | a link or redirect |

(The session cookie is a fifth kind, but only the server can read it.)

- **Server state is never copied into `useState`.** The users page is a Server Component that asks FastAPI on every request and renders the answer. After a mutation, the page is rendered again ([§14](#14-keeping-server-state-and-ui-in-sync)). There is no client-side copy that could go stale.
- **Form state belongs to one form instance.** `useActionState` holds whatever the last submission returned. Leaving the page throws it away, which is what you want.
- **UI state is the only state you write by hand**, and only where something must react *before* the server answers: a checkbox, a pending toggle.
- **URL state is for anything worth sharing or bookmarking.** Page 2 of the user list is a link; the Server Component reads `searchParams`.

## 6. React's state rules, applied

React's *Managing State* chapter has a few rules for choosing state. Here they are next to the code.

| React rule | In this app |
| --- | --- |
| Don't mirror props in state | `RoleToggle` gets `role` as a prop and never does `useState(role)`. `useOptimistic(role)` *starts* from the prop and goes back to it on its own |
| Avoid redundant state: compute what you can | `next` role is computed (`optimisticRole === "admin" ? "member" : "admin"`), as are `hasNext` (asked for 11 rows, show 10), `errors = state.errors ?? {}` and the badge label |
| Avoid contradictions: one value instead of flags that can disagree | the form has **one** state object from the action, not separate `isSubmitting`, `error`, `success` and `values` states that could say "success" and "error" at once |
| Keep state as close as possible to where it's used | "Show password" lives in the form, a toggle's error lives in that row; nothing is global |
| Lift state up when two components need it | not needed yet. If a "selected users" bulk action came later, the selection would move up to a shared client parent |
| Reducers and context | not needed: no component has more than three related updates, and nothing is passed through many levels |

The "before" version the Next.js guide warns about, written with plain state:

```tsx
const [isSubmitting, setIsSubmitting] = useState(false);
const [error, setError] = useState("");
async function handleSubmit(e) {
  e.preventDefault();
  setIsSubmitting(true);
  const result = await createUser(new FormData(e.currentTarget));
  setIsSubmitting(false);
  if (result.error) setError(result.error);
}
```

`useActionState` replaces all of it: `[state, formAction, isPending]`. The submission also runs as a transition, so the result and the refreshed list show up in the same render.

## 7. Where each piece of logic lives

| Code | Kind | Why it belongs there |
| --- | --- | --- |
| `app/users/page.tsx` | Server Component | needs the cookie and the API, has no event handlers, and its table ships **no JavaScript** |
| `app/login/page.tsx` | Server Component | static text plus `?expired`; the form inside it is the client part |
| `lib/api.ts`, `lib/auth.ts`, `lib/session.ts` | server-only modules (the DAL) | hold the API address, the token and the error mapping; `server-only` makes a client import a build error |
| `lib/actions.ts` | Server Actions | mutations: they run on the server, can set cookies, re-check the session, and can re-render the page in the same response |
| `create-user-form.tsx`, `login-form.tsx` | Client Components | need `useActionState` (form state) and `useState` (show password) |
| `submit-button.tsx` | Client Component | `useFormStatus` only works in a component *inside* the `<form>` |
| `role-toggle.tsx` | Client Component | `onClick`, `useOptimistic`, `useTransition` |
| `api-status.tsx` | Client Component | runs in the browser on a timer |
| `field.tsx` | shared component | no hooks and no handlers, so it can render on either side |
| `proxy.ts` | Proxy | must answer before any rendering starts |

**Why not make everything client-side** (a React SPA calling FastAPI)?

- **The token would have to be readable by JavaScript** to put it in the `Authorization` header, so one XSS bug could steal sessions.
- **Every endpoint would need CORS**, and the API URL would be public.
- **The first screen would be slower.** The browser downloads JS, renders a spinner, *then* asks for `/users/me`, *then* for `/users`: a waterfall over the user's network. Here those two calls happen server to server in about 20 ms (from the log) before the HTML is sent.
- **More JavaScript.** The table, pager and header have no client code at all.
- **Validation and error mapping would move into the bundle**, where anyone can read and skip it, and the server must re-check it anyway.

The client side keeps exactly what needs the browser: typing, clicking, instant feedback and a timer.

---

# Part 3: Forms

## 8. Life of a "Create user" submission

1. **The browser checks** `required`, `type="email"`, `minLength` and `maxLength`, and blocks obvious mistakes without a request.
2. **React starts a transition.** `useFormStatus` in `SubmitButton` reports `pending`, so the button shows "Creating..." and is disabled.
3. **POST `/users`** with the `Next-Action` header. The body holds the **previous state** and the `FormData`.
4. **The Server Action** (`createUser`) reads the fields as strings and calls `getCurrentUser()`, which asks FastAPI who the cookie belongs to. A member gets "Only admins can create users."
5. **`api.register()`** sends `POST /api/v1/auth/register` with JSON. FastAPI validates, checks the email is free, hashes with Argon2 and inserts the row → **201**.
6. **`refresh()`** tells Next.js to render the current route again inside the same response.
7. **One response carries both** the action's return value (`{ ok: true, message: "Created newbie (newbie@example.com)." }`) and the new page, which asks FastAPI for `/users/me` and `/users?skip=0&limit=11` again.
8. **React commits both together**: the green message appears, the form resets, and the new row is in the table.

The dev terminal shows the whole trip for one submission. User ids are shortened, and the `Cache skipped reason` lines are removed:

```text
[app] user_created user="cc1a95b3-…" by="589ca0b0-…"
 POST /users 200 in 129ms (next.js: 3ms, proxy.ts: 4ms, application-code: 122ms)
  └─ ƒ createUser({…previous state…}, {}) in 76ms lib/actions.ts
 │ GET http://localhost:8000/api/v1/users/me 200 in 5ms (cache skip)              ← step 4
 │ POST http://localhost:8000/api/v1/auth/register 201 in 67ms (cache skip)       ← step 5 (Argon2 is most of it)
 │ GET http://localhost:8000/api/v1/users/me 200 in 6ms (cache skip)              ← step 7, the re-render
 │ GET http://localhost:8000/api/v1/users?skip=0&limit=11 200 in 6ms (cache skip)
```

`/users/me` is called twice: once for the action's own check and once by the re-rendered page. `cache()` only removes duplicates *inside* one render, and these are two different renders.

## 9. Three layers of validation

| Layer | Where | Catches | Can be skipped? |
| --- | --- | --- | --- |
| Browser | `required`, `type="email"`, `minLength`, `maxLength` on the inputs | empty fields, `abc` as an email, a 10-character password, instantly | yes: devtools, `curl`, a script |
| Server Action | `lib/actions.ts` | wrong *types* (`formData.get` can return a `File`), an unknown role value | no |
| **FastAPI (Pydantic)** | `day-9/app/schemas/user.py` | **every rule**: email format, lengths, extra fields, duplicates | no; it is the source of truth |

The browser and FastAPI rules match (username 3–30, full name 1–100, password 15–128). The browser copy exists only for speed.

**Why the action doesn't validate with Zod**, unlike the Next.js forms guide. The guide's examples write to their own database, so the Server Action is the last check before the data is saved. Here FastAPI is that check, and it already returns precise, per-field messages. Copying the rules into Zod would put them in three places to keep in sync. Zod in the action would make sense if:

- Next.js wrote to a database directly;
- a round trip was expensive;
- or the app needed its own wording or translations.

Real messages the form showed during the browser tests:

| Input | Who rejected it | Shown under | Message |
| --- | --- | --- | --- |
| `a@b` | FastAPI (the browser accepts it) | Email | value is not a valid email address: The part after the @-sign is not valid. It should have a period. |
| `member@example.com` | FastAPI, 409 | Email | Email already registered |
| username `ab`* | FastAPI | Username | String should have at least 3 characters |
| empty full name* | FastAPI | Full name | String should have at least 1 character |
| password `short`* | FastAPI | Password | String should have at least 15 characters |
| `abc` as the email | the browser | (browser bubble) | request never sent |

\* The test removed the browser's `minlength`/`required` attributes first, to prove the server still enforces them.

The 409 is a plain `{"detail": "..."}` without a field. The action knows that a conflict on register means the email, so it places it under Email: `error.status === 409 ? { email: error.message } : error.fieldErrors`.

Accessibility: an input with an error gets `aria-invalid="true"` (the red border is styled with Tailwind's `aria-invalid:` variant) and `aria-describedby` pointing at its message. The success message uses `role="status"` and failures use `role="alert"`, so screen readers announce them.

## 10. Keeping input after an error, but never the password

React **resets an uncontrolled form after every action that finishes**, including one that returns an error. Without help, one typo would wipe all four fields. The fix from the React and Next.js docs is to return the values and use them as `defaultValue`:

```ts
return { values, errors, message: ... };          // createUser on failure
```
```tsx
<Field name="username" defaultValue={state.values?.username} error={errors.username} ... />
```

`values` has `email`, `username` and `full_name`, and **not `password`**. Two facts make that matter:

1. **The state travels.** It is serialized to the browser, then **sent back to the server** as `prevState` on the next submission.
2. **The dev server prints action arguments.** This line was captured after a failed submission:

   ```text
   └─ ƒ createUser({"errors":{"email":"Email already registered"},"values":{"email":"member@example.com","full_name":"New Bie","username":"newbie"}}, {}) in 19ms lib/actions.ts
   ```

   The `FormData` argument prints as `{}`, so the typed password is not in the log. Returned state is printed in full, though, so a returned password would have been. The user retypes the password, which is also what most sign-up forms do.

The test confirms all three: after an error the username and email are still there, the password field is empty, and a successful submission clears everything.

## 11. Every loading, success and error state

| Situation | What the user sees | Code |
| --- | --- | --- |
| `/users` is waiting for FastAPI | pulsing skeleton (`aria-busy`) | `app/users/loading.tsx` |
| a form is submitting | button text "Creating..." / "Logging in...", disabled | `useFormStatus` in `submit-button.tsx` |
| user created | green "Created newbie (newbie@example.com).", empty form, new row | `state.ok`, `refresh()` |
| field rejected by FastAPI | red text under the field, red border | `state.errors` → `Field` |
| request failed without a field (API down, not admin) | red box under the button, values kept | `state.message` |
| FastAPI accepts the connection but never answers | after 5 s: "The API took too long to answer." | `AbortSignal.timeout(5000)` in `lib/api.ts` |
| wrong password | red box, email kept | `LoginForm` |
| role change pending | new role shown at once, faded, button disabled | `useOptimistic`, `isPending` |
| role change failed | old role back, red text in that row | returned `{ error }` |
| `/users` failed (API down or 500) | "Could not load users", error ID, **Try again** | `app/users/error.tsx` |
| token refused by FastAPI | login page with "Your session has expired" | `getCurrentUser` → `?expired=1` |
| cookie expired while the page was open | the next submit or toggle goes to the login page | `getCurrentUser` → `redirect("/login")` inside the action |
| logged in as a member | "Admins only" page with Log out | `UsersPage` checks `me.role` |
| API status | green / red dot in the header | `api-status.tsx` |
| empty page (`?page=99`) | "No users on this page." | `UsersPage` |
| a hand-typed `?page=abc`, `0`, `2.7` or `1e21` | page 1 | `Number.isSafeInteger` in `UsersPage` |

![Error boundary while FastAPI is stopped](docs/error-boundary.png)

The screenshot is from dev mode, with FastAPI stopped. The badge has turned red on its own because the browser can't reach `/health`. In production the message from the server is hidden: the panel shows only its own text and the error ID, and the full error is in the server log with the same digest (Day 10).

## 12. Progressive enhancement, and where streaming breaks it

A form whose `action` is a Server Action is a real HTML form. React renders hidden fields that tell Next.js which action to run, so the form can submit before JavaScript loads, or with JavaScript turned off. The production test with JavaScript disabled:

| Step | Result |
| --- | --- |
| log in | **works**: the POST runs `login`, the cookie is set, the server redirects to `/users` |
| wrong password | **works**: the server renders the login page again with "Incorrect email or password" and the email filled in. `useActionState` puts the action's result into the HTML |
| the users page | **stays on the skeleton**: the form is in the HTML, but inside `<div hidden>` |
| API badge | stays "checking" (it needs JavaScript) |
| role toggles | rendered, but need JavaScript (`onClick`) |

The users page fails because of **streaming**. `loading.tsx` makes Next.js send the skeleton first and the real content later in the same response, and a tiny inline `<script>` then swaps it in. Without JavaScript that script never runs. The test confirmed the form exists and sits in a hidden `div`. The login page has no `loading.tsx`, so it works fine.

This is a real trade-off. Removing `app/users/loading.tsx` would make the whole page work without JavaScript, but users would stare at a blank tab while FastAPI answers. For an admin tool, the skeleton is the better choice.

---

# Part 4: Mutations, sync and fetching

## 13. Server Actions vs direct API calls

This app uses both, each where it fits.

| | Server Action (create user, change role, log in) | Direct `fetch` from the browser (`/health`) |
| --- | --- | --- |
| Who calls FastAPI | the Next.js server | the user's browser |
| Auth | httpOnly cookie → Bearer header, added on the server | none here; a protected endpoint would need a token readable by JavaScript |
| CORS needed | no (server to server) | **yes**: `http://localhost:3000` must be in `CORS_ORIGINS` |
| API address visible | no | yes, inlined in the bundle |
| Works before JS loads | yes (forms) | no |
| Updates the page | `refresh()`; the new UI comes in the same response | you update client state yourself |
| Pending / errors | `useActionState`, `useFormStatus`, `useTransition` | your own `useState` |
| Order | one at a time per tab (Next.js queues them) | in parallel |
| Best for | mutations from your own UI | public reads, polling, third-party APIs, or when there's no Next.js server (static export, mobile app) |

The health check is a good fit for a direct call: it's public, has no side effects, runs on a timer, and changes nothing on the page except a dot. If the backend's CORS list doesn't include the frontend, the badge shows **offline** even though the API is up. The browser blocks the response, and JavaScript gets the same `TypeError` as for a dead server. The browser console then shows a "blocked by CORS policy" error.

Server Actions are not the only server-side option. A **Route Handler** (`app/api/.../route.ts`) is a normal HTTP endpoint for things that aren't form mutations, such as webhooks or a JSON proxy for a mobile app. This app didn't need one.

## 14. Keeping server state and UI in sync

After a mutation, the screen must show what the database now holds. The rule here is that the UI **never patches its own copy**. The server renders the truth again.

| Tool | What it does | Use when |
| --- | --- | --- |
| **`refresh()`** (`next/cache`), used here | re-renders the current route in the action's response; invalidates nothing | the data isn't in Next.js' cache, which is the case here because every fetch is `no-store` |
| `revalidatePath("/users")` | marks a path's cached data stale, re-renders, and clears prefetched routes | cached data, or other routes that show the same data |
| `updateTag(tag)` | expires cached `fetch`/`"use cache"` entries tagged `tag`, read-your-own-writes | tagged cache entries |
| `revalidateTag(tag, "max")` | stale-while-revalidate, no immediate re-render | data where being a bit stale is fine |
| `router.refresh()` | the client-side version of `refresh()` | in a Client Component, e.g. after a direct `fetch` |

The log in [§8](#8-life-of-a-create-user-submission) shows `refresh()` at work: the page's two GETs run *inside* the `POST /users`, so the user sees the new row as soon as the action's response arrives, with no second request.

What this doesn't do is **push** changes. If another admin adds a user, you see it on your next navigation or submit. Live updates would need polling (SWR's `refreshInterval`), Server-Sent Events or WebSockets.

## 15. Optimistic updates

Clicking "Make admin" should feel instant, even though FastAPI takes some milliseconds and the network could take seconds. `useOptimistic` shows the expected result while the real one is on its way:

```tsx
const [optimisticRole, setOptimisticRole] = useOptimistic(role);   // role: from the server
const [isPending, startTransition] = useTransition();

function toggle() {
  setError("");
  startTransition(async () => {
    setOptimisticRole(next);                          // 1. shown on this frame
    const result = await changeRole(userId, next);    // 2. Server Action
    if (result.error) setError(result.error);         // 3. failure: explain it
  });                                                 // 4. transition over: back to `role`
}
```

| Time | Success | Failure (user deleted, API down) |
| --- | --- | --- |
| click | badge says **admin**, faded; button disabled | same |
| server | `PATCH …/role` → 200, `refresh()` | `PATCH` → 404, or `fetch` fails → 503 |
| response | new `role` prop = `admin` | action returns `{ error }`; `role` prop is still `member` |
| transition ends | optimistic value is dropped; prop says admin | optimistic value is dropped; **badge goes back to member**, error shown |

Rolling back takes no code. The optimistic value only lasts as long as the transition, and afterwards the component shows the `role` prop again. On success the prop is already new; on failure it never changed.

The browser tests covered all three cases:

- **Slow network**: the request was held back 1.5 s; the badge already said `admin` when checked 200 ms after the click, and the button was disabled.
- **The user was deleted behind the page's back** (through the API): "User not found", badge back to `admin` (its real role).
- **FastAPI stopped**: "The API is not reachable.", badge back to `member`.

Details that matter:

- `setError("")` runs **before** `startTransition`. State updates inside a transition wait until it ends, so clearing the old error inside would keep it on screen during the request.
- `setError` **after `await`** is not part of the transition, which React documents as a current limitation. That's fine here, because it should appear at once anyway.
- Expected failures are **returned**, not thrown. An error thrown inside the transition goes to the nearest `error.tsx` and replaces the whole page.
- Your own row shows "you" instead of a button. FastAPI refuses to change your own role ("You can't change your own role"), so the UI doesn't offer it.

**Why the create form isn't optimistic:** the server assigns the id and `created_at`, validation often fails, and a fake row in a table of real users is confusing. The guide's optimistic examples are for actions that almost always succeed, such as toggles, likes and comments.

## 16. Server-side vs client-side data fetching

| | Server-side (users list) | Client-side (API badge) |
| --- | --- | --- |
| Where | `await api.listUsers()` in `app/users/page.tsx` | `fetch` in `useEffect` in `api-status.tsx` |
| When | before the HTML is sent (with `loading.tsx` streaming) | after the JavaScript loads and the component mounts |
| Secrets | can use the cookie, server env vars | only public data |
| First paint | already has the data | shows "checking" first |
| Keeps updating | no, only on navigation or `refresh()` | yes, every 10 s |
| Loading UI | `loading.tsx` / `<Suspense>` | your own state (`null` = checking) |

**The list:** two calls in a row, `getCurrentUser()` *then* `listUsers()`. That is a waterfall **on purpose**: the role decides whether to ask for the list at all. Independent calls should start together with `Promise.all` (Day 10's dashboard does).

**Pagination:** FastAPI takes `skip` and `limit` (max 100) and returns no total. The page asks for **11** rows and shows 10; an 11th row means there is a next page.

`?page=` comes from the address bar, so it can be anything. Only a whole, positive, safe number is used; anything else shows page 1:

```ts
const requested = Number(page);
const current = Number.isSafeInteger(requested) && requested > 0 ? requested : 1;
```

The first version used `Math.max(1, Math.floor(Number(page)) || 1)`. A review test sent `?page=1e21`. JavaScript wrote the offset as `skip=1e+22`, FastAPI answered 422 because that isn't an integer, and the page showed the error panel with the message "Please fix the highlighted fields.", which made no sense there.

**The badge** is a plain `useEffect` with the two pieces of cleanup every fetching effect needs:

```tsx
useEffect(() => {
  let active = true;                                  // ignore answers after unmount
  async function check() { /* fetch, then if (active) setOnline(...) */ }
  check();
  const timer = setInterval(check, 10_000);
  return () => { active = false; clearInterval(timer); };
}, []);
```

That's fine for one tiny request. The Next.js and React docs point to better tools once it's more than that:

- **Pass a promise to a Client Component and read it with `use()`.** The server starts the request, and the client shows it when it's ready. This needs no library.
- **SWR or TanStack Query.** They handle caching between components, refetching when the tab gets focus, polling, de-duplicating requests and optimistic cache updates.

In dev, React Strict Mode mounts components twice to expose missing cleanup. That is why the error boundary's `console.error` appeared twice in the dev log ([§18](#18-what-the-logs-show)).

---

# Part 5: Errors, logs and security

## 17. Expected vs unexpected errors

**Expected errors are returned as values. Unexpected ones are thrown.** That's the rule from Day 10, applied to an API.

| Error | Where it's handled | The user sees |
| --- | --- | --- |
| 401 at login | `login` returns it | "Incorrect email or password" |
| 401 on `/users/me` | `getCurrentUser` redirects | login page with "session expired" |
| no cookie when an action runs (it expired) | `getCurrentUser` redirects; the action re-throws the redirect | login page |
| member opens `/users` | `UsersPage` | "Admins only" |
| member calls an action | the action returns it | "Only admins can …" |
| 422 | `createUser` returns field errors | messages under the fields |
| 409 | `createUser` returns it under email | "Email already registered" |
| 404 on role change | `changeRole` returns it | "User not found", rollback |
| 503 (API down / timeout) **in an action** | the action returns it | form or row message, values kept, rollback |
| 503 / 500 **while rendering** `/users` | thrown → `app/users/error.tsx` | error panel, error ID, Try again |
| a bug (anything that isn't an `ApiError`) | thrown → error boundary | error panel |

Every action follows the same pattern, and the order matters:

```ts
try {
  const me = await getCurrentUser();          // inside the try
  ...
} catch (error) {
  if (!(error instanceof ApiError)) throw error;   // redirects and bugs keep going
  return { error: error.message };
}
```

- **Only `ApiError` is caught.** `redirect()` throws an error of its own kind. Re-throwing everything that isn't an `ApiError` lets the session redirect through, and lets real bugs reach the error boundary instead of becoming a vague message.
- **`getCurrentUser()` is inside the `try`.** The first version called it before the `try`. With FastAPI stopped, clicking a role toggle then threw from `getCurrentUser`, and **the whole page was replaced** by the error panel instead of showing a message in that row. The outage test caught this. After moving the call inside, the same click shows "The API is not reachable." next to the button and rolls back.

**Try again**: `error.tsx` receives `retry()`, which re-renders the segment and fetches again. In the outage test, FastAPI was started again, **Try again** was clicked, and the table came back without reloading the page.

## 18. What the logs show

`next.config.ts` turns on `logging.fetches.fullUrl`, so in dev each page request lists the server-side `fetch` calls it made. That makes the Next.js → FastAPI traffic visible:

```text
 GET /users?page=2 200 in 49ms (next.js: 4ms, proxy.ts: 4ms, application-code: 41ms)
 │ GET http://localhost:8000/api/v1/users/me 200 in 5ms (cache skip)
 │ │ Cache skipped reason: (cache: no-store)
 │ GET http://localhost:8000/api/v1/users?skip=10&limit=11 200 in 6ms (cache skip)
 │ │ Cache skipped reason: (cache: no-store)
```

- `proxy.ts: 4ms`: time spent in the Proxy. It only appears on `/users` routes, because of the `matcher`.
- `└─ ƒ name(args)`: a Server Action call and its arguments (`logging.serverFunctions`, on by default in dev). `FormData` prints as `{}`.
- `[app] …`: this app's own events, from `lib/log.ts`.

A failed role change (the user had been deleted):

```text
[app] api_failed method="PATCH" path="/users/cc1a95b3-…/role" status=404
 POST /users?page=2 200 in 26ms (next.js: 4ms, proxy.ts: 4ms, application-code: 19ms)
  └─ ƒ changeRole("cc1a95b3-…", "member") in 14ms lib/actions.ts
 │ GET http://localhost:8000/api/v1/users/me 200 in 4ms (cache skip)
 │ PATCH http://localhost:8000/api/v1/users/cc1a95b3-…/role 404 in 6ms (cache skip)
```

The POST is a 200 because the action *returned* the error. There is no re-render, because `refresh()` only runs on success.

The page render with FastAPI stopped (dev):

```text
[app] api_unreachable method="GET" path="/users/me" timedOut=false
⨯ Error: The API is not reachable.
    at request (lib/api.ts:50:11)
    at async (lib/auth.ts:10:12)
    at async UsersPage (app/users/page.tsx:15:14)
  ... {
  status: 503,
  fieldErrors: {},
  digest: '2927250854'
}
[browser] Users page failed: Error: The API is not reachable.      ← error.tsx's console.error, forwarded in dev
```

**Production** (`next start`) prints no request or fetch lines, only what the app logs itself. That's why `lib/api.ts` logs every failure:

```text
[app] api_failed method="POST" path="/auth/login" status=401
[app] login_failed status=401
[app] api_failed method="POST" path="/auth/register" status=422
[app] user_rejected status=422 fields=["email"]
[app] user_created user="48413d49-…" by="589ca0b0-…"
[app] role_changed user="48413d49-…" role="admin" by="589ca0b0-…"
[app] api_failed method="PATCH" path="/users/48413d49-…/role" status=404
[app] api_failed method="GET" path="/users/me" status=401
```

**The FastAPI side** logs the same events from its own point of view (timestamps removed):

```text
WARNING app.audit login_failed ip=127.0.0.1
INFO app.audit login_ok user=589ca0b0-… ip=127.0.0.1
INFO app.audit user_registered user=cc1a95b3-…
INFO app.audit role_changed by=589ca0b0-… user=cc1a95b3-… role=admin
INFO:     127.0.0.1:51026 - "PATCH /api/v1/users/cc1a95b3-…/role HTTP/1.1" 200 OK
WARNING app.audit invalid_token reason=DecodeError ip=127.0.0.1
```

Note `ip=127.0.0.1`. FastAPI now sees the **Next.js server's** address, not the user's, because every call is server to server. To keep the real IP in the audit log, Next.js would forward it in `X-Forwarded-For`, and FastAPI would trust that header only from the Next.js server. Uvicorn's `--forwarded-allow-ips` does exactly that. It isn't set up here, but a production setup needs it.

## 19. Security notes

**A Server Action is a public endpoint.** Hiding a button is not a security check: anyone can POST to an action with its id. The Next.js docs say to check auth and validate input *inside* every action. These requests were sent with `curl` straight to the production server, bypassing the UI:

```text
# a member's valid session cookie, asking to make another member an admin
$ curl -X POST localhost:3000/users -H "Next-Action: <changeRole id>" -H "Cookie: session=<member token>" \
       -H "Content-Type: text/plain;charset=UTF-8" --data '["<member id>","admin"]'
1:{"error":"Only admins can change roles."}             # the user is still "member"

# an admin's cookie, but a role value the UI never sends
--data '["<member id>","superuser"]'
1:{"error":"Unknown role."}

# an admin's cookie, trying to escape the URL path
--data '["../../auth/register","admin"]'
1:{"error":"Not Found"}                                  # sent as /users/..%2F..%2Fauth%2Fregister/role

# no cookie at all
--data '["<member id>","admin"]'
HTTP/1.1 200 OK, x-action-redirect: /login;push          # the action redirected; the role didn't change
```

The action ids come from `.next/server/server-reference-manifest.json` and change with every build. The requests copy the browser's `Content-Type: text/plain;charset=UTF-8`. With curl's default form type, Next.js answered with its 404 page instead.

- The member passed `proxy.ts` (the cookie exists). The action's own role check stopped it, and FastAPI would have refused it anyway: defense in depth.
- The request without a cookie also reached the action, because the Proxy only redirects `GET`s ([§4](#4-logging-in-logging-out-expired-sessions)), and `getCurrentUser()` turned it away.
- `encodeURIComponent` keeps an id from the browser inside its path segment.
- **Return only what the UI needs.** The actions return messages and field errors, never raw API records.

Two kinds of request are refused by Next.js itself, before any action code runs:

| Request | Response | Terminal |
| --- | --- | --- |
| an action id that doesn't exist in this build | **409**, body `Server Action unavailable.`, header `x-nextjs-action-not-found: 1` | `Error: Failed to find Server Action "60dead…". This request might be from an older or newer deployment.` |
| an existing action, but `Origin: https://evil.example` | **500**, body `1:E{"digest":"3226833903"}` | `` `x-forwarded-host` header with value `localhost:3000` does not match `origin` header with value `evil.example` from a forwarded Server Actions request. Aborting the action. `` then `⨯ Error: Invalid Server Actions request.` |

Also in place:

- **The token never reaches JavaScript** (httpOnly cookie), and the data-access code can't reach the browser (`server-only`).
- **CSRF:** Next.js rejects action POSTs whose `Origin` doesn't match the `Host` (the table above), and the cookie is `SameSite=Lax`.
- **Secrets stay out of `NEXT_PUBLIC_`.** Anything with that prefix is pasted into the bundle; check `.next/static` if unsure ([§2](#2-configuration-two-api-urls)).
- **The password** is never logged, never returned in form state and never stored by Next.js. It goes from `FormData` straight into the JSON body sent to FastAPI.


## 20. Errors you may hit (reproduced)

Each row was reproduced against this app and the `day-9/` backend while checking this README. The quoted text is what the terminal, the browser console or the page showed. For mistakes in Next.js code itself, such as a hook in a Server Component, `redirect()` inside `try` or a missing `"use client"`, see Day 10's catalogue.

**Starting the backend**

| Symptom | Message | Cause | Fix |
| --- | --- | --- | --- |
| `alembic upgrade head` fails | `psycopg.errors.UndefinedFunction: function uuidv7() does not exist` | PostgreSQL older than 18. The tables use `uuidv7()` for ids | use the PostgreSQL 18 container from Day 3 (`sudo docker start postgres`) |
| FastAPI won't start | `pydantic_settings.exceptions.SettingsError: error parsing value for field "cors_origins" from source "EnvSettingsSource"` | `CORS_ORIGINS=http://localhost:3000`. A list has to be written as JSON | `CORS_ORIGINS=["http://localhost:3000"]` |
| FastAPI won't start | `Value error, list the exact origins; "*" would allow every website` | `CORS_ORIGINS=["*"]`, refused by the Day 7 validator | list the exact origins |

**Starting the frontend**

| Symptom | Message | Cause | Fix |
| --- | --- | --- | --- |
| `npm run dev` runs on port 3001, and the badge says "API offline" | `⚠ Port 3000 is in use by process 21883, using available port 3001 instead.` (or "by an unknown process"), then in the browser console the CORS error for origin `http://localhost:3001` | something, often an old dev server, still holds port 3000, and `http://localhost:3001` isn't in `CORS_ORIGINS` | stop the other process. `next dev -p 3000` fails loudly instead: `Error: listen EADDRINUSE: address already in use :::3000` |
| the page loads, but nothing reacts: the badge stays on "checking" and forms reload the whole page | terminal: `⚠ Blocked cross-origin request to Next.js dev resource /_next/hmr from "127.0.0.1".` | the app was opened as `http://127.0.0.1:3000`. The dev server blocks its dev resources for host names it doesn't know, and in this test React never hydrated the page | open `http://localhost:3000`, or add `allowedDevOrigins: ["127.0.0.1"]` to `next.config.ts` (and that origin to `CORS_ORIGINS` for the badge) |
| `NEXT_PUBLIC_API_URL` was changed, but the browser still calls the old address | none | the value was pasted into the bundle when the app was built ([§2](#2-configuration-two-api-urls)) | build again (`npm run build`) |

**Using the app**

| Symptom | Message | Cause | Fix |
| --- | --- | --- | --- |
| "API offline" while FastAPI is running, and the table still loads | browser console: `Access to fetch at 'http://localhost:8000/health' from origin 'http://localhost:3000' has been blocked by CORS policy: No 'Access-Control-Allow-Origin' header is present on the requested resource.` | the frontend's origin isn't in `CORS_ORIGINS`. Only the badge calls FastAPI from the browser, so only the badge breaks | add `"http://localhost:3000"` to `CORS_ORIGINS` in `day-9/.env`, restart FastAPI |
| a form or toggle says "The API is not reachable."; a reload shows "Could not load users" | `[app] api_unreachable method="POST" path="/auth/login" timedOut=false` | FastAPI isn't running, or `API_URL` points to the wrong place | start FastAPI, check `API_URL` |
| "The API took too long to answer." after 5 seconds | `[app] api_unreachable method="POST" path="/auth/login" timedOut=true` | something accepted the connection but never answered (reproduced with a socket that never replies) | check what listens on the port: a stuck FastAPI, a debugger paused at a breakpoint, a different program |
| "Admins only" right after logging in | none | the account is a member, and the first admin can't be made through the API | `uv run python -m app.make_admin <email>` in `day-9/`, then reload. The role is read from FastAPI on every request, so there's no need to log in again |
| the login page says "Your session has expired" | FastAPI, for a damaged token: `WARNING app.audit invalid_token reason=DecodeError ip=127.0.0.1` | the cookie exists, but FastAPI refused the token: the user was deleted, `JWT_SECRET_KEY` changed, or the cookie was edited | log in again |
| "Incorrect email or password" | `[app] login_failed status=401`, and FastAPI logs `login_failed ip=127.0.0.1` | wrong email or password. The API deliberately doesn't say which one | check the account in FastAPI's `/docs` |
| a tab opened before a rebuild submits a form (reproduced with a made-up action id) | terminal: `Error: Failed to find Server Action "…". This request might be from an older or newer deployment.`; response 409 `Server Action unavailable.` | action ids change with every build, and the old tab still has the old ones | reload the tab |
| an action is refused with a 500 | terminal: `⨯ Error: Invalid Server Actions request.` after the `Origin` mismatch line ([§19](#19-security-notes)) | the POST came from another site, or a reverse proxy changed the `Host` header | from another site, this is CSRF protection working. Behind your own proxy, list its domain in `experimental.serverActions.allowedOrigins` |

**Found and fixed while testing.** These are kept here because they are easy to make again:

| Symptom | Message | Cause | Fix |
| --- | --- | --- | --- |
| after a long break, **Create user** replaced the page with "Could not load users" | browser: `Error: An unexpected response was received from the server.` | `proxy.ts` redirected the action's POST, and a redirect to an HTML page isn't an action result | the Proxy only redirects `GET`s; the actions check the session themselves ([§4](#4-logging-in-logging-out-expired-sessions)) |
| a toggle with FastAPI stopped replaced the whole page, not just its row | the action threw `The API is not reachable.` instead of returning it | `getCurrentUser()` was called before the `try` in the action | call it inside the `try` ([§17](#17-expected-vs-unexpected-errors)) |
| `?page=1e21` showed the error panel | `[app] api_failed method="GET" path="/users?skip=1e+22&limit=11" status=422` | a huge number was written as `1e+22`, which FastAPI's `int` refuses | use only safe whole numbers ([§16](#16-server-side-vs-client-side-data-fetching)) |
| logged-out `/users` answered 200 | none: a skeleton, then a client-side redirect | `loading.tsx` had already streamed the 200 before `redirect()` ran | `proxy.ts` sends a real 307 ([§4](#4-logging-in-logging-out-expired-sessions)) |

---

## Hands-on results

Everything ran against the real FastAPI app (`day-9/`, unchanged) and a scratch PostgreSQL database on port 5433. `CORS_ORIGINS` was set to `["http://localhost:3000"]` for the run.

The usual PostgreSQL 18 container needs `sudo` to start, so the scratch database was a local PostgreSQL 16.2. The migrations use `uuidv7()`, which only exists from PostgreSQL 18, so a stand-in function based on `gen_random_uuid()` was added for the test. No backend code was changed.

| Check | Result |
| --- | --- |
| `npm run lint` | clean |
| `npm run typecheck` | clean |
| `npm run build` | `○ /`, `ƒ /login`, `ƒ /users`, `ƒ Proxy (Middleware)` |
| `npm audit` | 0 vulnerabilities |
| Browser test, dev (Playwright, Chromium) | **37 / 37**, run twice |
| Browser test, production | **37 / 37**, run twice |
| API outage test, dev (FastAPI stopped, replaced by a socket that never answers, restarted, and restarted without CORS) | **15 / 15**, run twice |
| No-JavaScript test, production | login and the wrong-password message work; `/users` stays on its skeleton ([§12](#12-progressive-enhancement-and-where-streaming-breaks-it)) |
| Direct `curl` calls to `changeRole` | member refused, unknown role refused, path escape → 404, no cookie → redirect to `/login`, unknown action id → 409, foreign `Origin` → 500 |
| Odd `?page=` values (`abc`, `-3`, `0`, `2.7`, `1e21`, a 17-digit number) | page 1, no API error |
| Browser bundle search | no `api/v1`, `Bearer`, `auth/register` or `access_token`; the public URL is inlined |
| Error catalogue ([§20](#20-errors-you-may-hit-reproduced)) | every row reproduced |

The 37 browser checks:

1. **Logged out:** `/users` answers 307 to `/login`, the browser lands there, and the badge reaches `/health`.
2. **Login:** a wrong password shows the API's message, keeps the email and clears the password.
3. **Cookie:** `httpOnly`, `SameSite=Lax`, 30 minutes, and invisible to `document.cookie`.
4. **List:** page 1 has 10 rows, and your own row says "you" instead of showing a button.
5. **Validation:**
   - the Pydantic email error appears under Email, with `aria-invalid`;
   - the username is kept and the password is not;
   - the 409 appears under Email;
   - with the browser's checks removed, FastAPI still rejects a 2-character username, an empty full name and a short password.
6. **Create:** "Show password" switches the input type, and a valid user gets the success message, an empty form and no field errors.
7. **Pager:** Next is shown, and the new user is on page 2.
8. **Optimistic toggle** (with the request held back 1.5 s):
   - the badge changes before the server answers, and the button is disabled;
   - the role survives a reload;
   - on a user deleted behind the page's back, it shows "User not found" and rolls back, and the user is gone after a reload.
9. **Sessions:**
   - logout deletes the cookie;
   - a fake token leads to `/login?expired=1` with the notice;
   - a member sees "Admins only";
   - after the cookie is cleared, both a submit and a toggle land on `/login`.

The 15 outage checks:

1. **FastAPI stopped:**
   - **create:** the message appears under the button, the values are kept, and the page stays;
   - **toggle:** the message appears in the row, and the badge rolls back;
   - **elsewhere:** the header badge turns offline on its own, a reload shows the error panel with an error ID, and the login form shows the message.
2. **A socket that never answers:** "The API took too long to answer." after about 5 s (5.4 s measured).
3. **FastAPI restarted:** **Try again** brings the table back without a page reload, and the badge goes back online.
4. **FastAPI restarted without the frontend in `CORS_ORIGINS`:** the badge says offline, while the server-rendered table still works.

The Playwright scripts were throwaway files run from outside the project, so they aren't part of `day-11/`.

## Resources

**Official docs** (the copies bundled with Next.js 16.5.3 in `node_modules/next/dist/docs/` were used for this README):

- Next.js: [Forms](https://nextjs.org/docs/app/guides/forms), [Mutating data](https://nextjs.org/docs/app/getting-started/mutating-data), [Server Actions and Mutations](https://nextjs.org/docs/app/guides/server-actions), [Fetching data](https://nextjs.org/docs/app/getting-started/fetching-data), [Client-side data fetching](https://nextjs.org/docs/app/guides/client-side-data-fetching), [Building interactive apps](https://nextjs.org/docs/app/guides/interactive-apps), [Authentication](https://nextjs.org/docs/app/guides/authentication), [Data security](https://nextjs.org/docs/app/guides/data-security), [Environment variables](https://nextjs.org/docs/app/guides/environment-variables), [`refresh`](https://nextjs.org/docs/app/api-reference/functions/refresh), [`proxy.js`](https://nextjs.org/docs/app/api-reference/file-conventions/proxy), [`logging`](https://nextjs.org/docs/app/api-reference/config/next-config-js/logging)
- React: [Managing State](https://react.dev/learn/managing-state), [Choosing the State Structure](https://react.dev/learn/choosing-the-state-structure), [Adding Interactivity](https://react.dev/learn/adding-interactivity), [You Might Not Need an Effect](https://react.dev/learn/you-might-not-need-an-effect), [`useActionState`](https://react.dev/reference/react/useActionState), [`useOptimistic`](https://react.dev/reference/react/useOptimistic), [`useTransition`](https://react.dev/reference/react/useTransition), [`useFormStatus`](https://react.dev/reference/react-dom/hooks/useFormStatus), [`<form>`](https://react.dev/reference/react-dom/components/form)

**Course and video:**

- Next.js Learn, the dashboard course: [Mutating Data](https://nextjs.org/learn/dashboard-app/mutating-data), [Handling Errors](https://nextjs.org/learn/dashboard-app/handling-errors), [Improving Accessibility](https://nextjs.org/learn/dashboard-app/improving-accessibility) (server-side form validation with `useActionState`)
- [Using Forms in Next.js (Server Actions, Revalidating Data)](https://www.youtube.com/watch?v=dDpZfOQBMaU) (10 minutes, Lee Robinson's channel). This is the video that the Next.js 14 "Server Actions and Mutations" docs page linked to. It was made for Next.js 14, so some APIs may have changed since. Read it next to the current guides above.
- [Vercel on YouTube](https://www.youtube.com/@VercelHQ): the task names a Vercel video called "Server Actions and Mutations". A web search didn't find one under that exact title, so search the channel for it.

**Libraries mentioned:** [SWR](https://swr.vercel.app), [TanStack Query](https://tanstack.com/query), [Zod](https://zod.dev)

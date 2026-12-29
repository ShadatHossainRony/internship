# Day 10: Next.js Fundamentals

A small **Task Board** built with the Next.js 16 App Router. It has a dashboard, a project list with search, and a project page where you add and complete tasks. Data lives in memory on the server (no backend yet).

The app is small on purpose, and every feature in it maps to one concept of the day:

- **Routing:** the root layout, nested layouts and a dynamic `[id]` route.
- **Server and Client Components:** pages stay on the server, and only the interactive parts use `"use client"`.
- **URL state:** `searchParams` and `useSearchParams`.
- **Navigation:** `<Link>`, `useRouter` and `redirect()`.
- **Loading and errors:** `loading.tsx`, `error.tsx`, `not-found.tsx` and `global-error.tsx`.
- **Server Actions:** form handling with `useActionState`.
- **Observability:** logging and error reporting with `instrumentation.ts`.

The notes explain how Next.js works. They focus on two things you will deal with every day: **what Next.js logs, and where**, and **how it creates, reports and handles errors**. Every log line and error message quoted below was captured from this app running on Next.js 16.5.1, not copied from a tutorial.

## Version

| Package | Version |
|---------|---------|
| Next.js | 16.5.1 (App Router, Turbopack) |
| React / React DOM | 19.3.1 |
| Tailwind CSS | 4.3.3 |
| Node.js | 20.20 (Next.js 16 needs 20.9 or newer) |

The task asks for v16.3.x. On the day of writing, the GitHub advisory database lists 9 advisories that affect `next@16.3.8`, the last 16.3 release. Three of them are serious:

- **GHSA-673q-mjm6-r5xr (critical):** remote code execution in `use cache`.
- **GHSA-2464-fhr4-w9xw (critical):** remote code execution in image optimization with SVG files.
- **GHSA-p3m5-59mp-jv5r (high):** denial of service through Server Actions.

They were fixed in 16.4.1 and 16.4.5, and the 16.3 line got no patch. **16.5.1 is the current stable v16 and has no listed advisories**, so the project uses it. Everything the task names (App Router, Server Actions, file conventions) works the same in 16.3 and 16.5.

## Setup

```bash
cd day-10
npm install
npm run dev            # http://localhost:3000, development mode
npm run build          # production build, prints the route table
npm start              # serves the production build
npm run lint           # ESLint (next/core-web-vitals + TypeScript rules)
npm run typecheck      # generates route types, then tsc --noEmit
```

No `.env` is needed. The official docs for the installed version ship inside the package at `node_modules/next/dist/docs/` (the same pages as nextjs.org), so they can be read offline.

## A tour of the app

| URL | What you see | What it demonstrates |
|-----|--------------|----------------------|
| `/` | Counts of projects and tasks, the last 5 changes | Server Component page, prerendered at build time, refreshed by Server Actions |
| `/projects` | Project cards and a live search box | `searchParams` prop on the server, `useSearchParams` + `router.replace` in the browser, `loading.tsx` |
| `/projects?q=mobile` | Only matching projects | The URL is the state: shareable, survives reload |
| `/projects/website` | Tasks, "Add task" form, All/Open/Done tabs | Dynamic segment `[id]`, Server Actions, `useActionState`, nested layout (sidebar) |
| `/projects/website?show=done` | Only finished tasks | Filtering by search params with plain `<Link>`s |
| `/projects/website?show=bogus` | Sent to `/projects/website` | `redirect()` for an invalid filter |
| `/projects/legacy-import` | Every other load fails with an error panel and an "Error ID"; "Try again" loads it | `error.tsx`, `retry()`, error digest, `onRequestError` |
| `/projects/nope` | "Project not found", sidebar still visible | `notFound()` + a nested `not-found.tsx` |
| `/anything-else` | "Page not found" with a real 404 status | Root `not-found.tsx` |

![Project page with a validation error from the Server Action](docs/project-page.png)

The "Legacy import" project stands for a backend that sometimes fails: its loader throws on odd-numbered loads. This gives the error boundary something real to catch, and "Try again" succeeds on the next load.

## Project structure

```
day-10/
├── app/                          routes: every folder is a URL segment
│   ├── layout.tsx                root layout: <html>, <body>, header with nav (Server)
│   ├── page.tsx                  /  dashboard (Server)
│   ├── error.tsx                 error boundary for pages under the root layout (Client)
│   ├── global-error.tsx          last-resort boundary that replaces the root layout (Client)
│   ├── not-found.tsx             404 for unknown URLs (Server)
│   ├── globals.css               Tailwind
│   ├── projects/
│   │   ├── layout.tsx            nested layout: project sidebar (Server)
│   │   ├── page.tsx              /projects  list + search (Server)
│   │   ├── loading.tsx           skeleton while the list renders (Server)
│   │   └── [id]/
│   │       ├── page.tsx          /projects/:id  tasks, form, tabs (Server)
│   │       ├── loading.tsx       skeleton while the project renders
│   │       ├── error.tsx         boundary for this segment only (Client)
│   │       └── not-found.tsx     "Project not found" (Server)
│   └── ui/                       not a route (no page.tsx inside)
│       ├── nav-link.tsx          link that highlights itself (Client: usePathname)
│       ├── search-box.tsx        live search (Client: useSearchParams, useRouter)
│       ├── new-task-form.tsx     form state and pending state (Client: useActionState)
│       └── error-panel.tsx       shared UI for both error.tsx files (Client)
├── lib/
│   ├── data.ts                   in-memory store, marked `server-only`
│   ├── actions.ts                Server Actions: createTask, toggleTask ("use server")
│   └── log.ts                    one-line `[app] event key=value` logger
├── instrumentation.ts            server hooks: register(), onRequestError()
├── instrumentation-client.ts     browser hooks: navigation + global error listeners
├── next.config.ts                logging config, Tailwind loader for Turbopack
└── docs/                         screenshots used in this README
```

### Assignment checklist

| Requirement | Where |
|-------------|-------|
| Next.js 16 App Router project | `package.json` (`next@16.5.1`), `app/` |
| Shared root layout + nested layout | `app/layout.tsx` (header) and `app/projects/layout.tsx` (sidebar) |
| Client-side `<Link>` navigation | header, sidebar, cards and filter tabs |
| Dynamic route | `app/projects/[id]/page.tsx` |
| Pages stay Server Components | every `page.tsx` and `layout.tsx` |
| Interactive UI isolated in Client Components | `app/ui/nav-link.tsx`, `search-box.tsx`, `new-task-form.tsx` |
| Read URL/search params | `searchParams` in both pages, `useSearchParams` in `SearchBox`, `params` in `[id]` |
| `loading.tsx` | `app/projects/loading.tsx`, `app/projects/[id]/loading.tsx` |
| `error.tsx` | `app/error.tsx`, `app/projects/[id]/error.tsx` (+ `global-error.tsx`) |
| Server Action for a form mutation with in-memory state | `lib/actions.ts` + `lib/data.ts`, used by `NewTaskForm` and the Done/Reopen forms |

---

# Notes, part 1: how the App Router works

## 1. What Next.js adds to React

React only describes UI as components. Next.js is a framework around it that decides:

- **Which component renders for a URL** (file-system routing).
- **Where each component runs** (server, browser, or both).
- **When it renders** (at build time, or on each request).
- **How data changes reach the server** (Server Actions).
- **How the result reaches the browser** (HTML first, then a stream of updates, then JavaScript).

It also bundles the code (Turbopack is the default bundler in v16), optimizes fonts and images, and gives you the dev server with its error overlay.

Next.js has two routers. The **App Router** (`app/` folder) is the modern one, built on React Server Components. The **Pages Router** (`pages/` folder) is the older one, still supported. Tutorials that use `getServerSideProps`, `getStaticProps`, `_app.tsx` or `next/router` are Pages Router code and do not apply here.

## 2. Routing: folders are URLs, special files are UI

A folder inside `app/` is a URL segment. A folder only becomes a public page when it contains `page.tsx`. Next.js gives meaning to these file names inside a segment:

| File | Role |
|------|------|
| `layout.tsx` | UI shared by the segment and everything below it. Stays mounted while you navigate inside it |
| `page.tsx` | The UI of the URL itself. Without it the folder is not routable |
| `loading.tsx` | Loading UI, shown while the segment renders (a React `<Suspense>` boundary) |
| `error.tsx` | Fallback UI when rendering throws (a React error boundary). Must be a Client Component |
| `not-found.tsx` | UI for `notFound()` in this segment. The root one also serves unknown URLs |
| `global-error.tsx` | Replaces the whole root layout when the root layout itself fails |
| `template.tsx` | Like a layout, but remounts on navigation (state resets). Not used here |
| `route.ts` | An HTTP endpoint (GET/POST handler) instead of a page. Not used here |

Next.js nests these files in a fixed order. For one segment the tree is:

```tsx
<Layout>
  <Template>
    <ErrorBoundary fallback={<Error />}>          {/* error.tsx */}
      <Suspense fallback={<Loading />}>           {/* loading.tsx */}
        <NotFoundBoundary fallback={<NotFound />}> {/* not-found.tsx */}
          <Page />                                {/* or the next segment's Layout */}
```

This one picture explains most of the behavior:

- `error.tsx` catches errors from the page and from **child** segments, but **not from the `layout.tsx` of its own segment**, because the layout is outside it. A layout's errors go to the parent segment's `error.tsx`. The root layout's errors go to `global-error.tsx`.
- `loading.tsx` sits inside the layout, so the layout must finish rendering before the loading UI can show. Keep slow data out of layouts.
- In this app, `app/projects/[id]/error.tsx` sits inside `app/projects/layout.tsx`. When a project fails, the sidebar stays and only the main area shows the error.

Other folder conventions: `[id]` is a dynamic segment, `[...slug]` catches all the remaining segments, `(group)` is a folder that is left out of the URL, and `_folder` is private (never routed). Any other file in a folder, such as `app/ui/*.tsx`, is just a module and never becomes a URL.

## 3. Server Components and Client Components

This is the core mental model of modern Next.js.

**Every component in `app/` is a Server Component unless its module, or a module that imports it, starts with `"use client"`.**

| | Server Component | Client Component |
|-|------------------|------------------|
| Runs on the server | yes (only there) | yes, to produce the first HTML |
| Runs in the browser | **no**, its code is never sent | yes, hydrated and then re-rendered on updates |
| Can be `async` and `await` data | yes | no |
| Can read the database, files, secrets | yes | no (non-`NEXT_PUBLIC_` env vars are empty in the browser) |
| Can use `useState`, `useEffect`, event handlers | no | yes |
| Can use browser APIs (`window`, `localStorage`) | no | yes, inside effects or handlers |
| Adds JavaScript to the bundle | no | yes, including everything it imports |

"Client" does not mean "browser only". A Client Component also renders on the server for the first HTML, and then **again** in the browser when React hydrates it. On a direct visit, a `console.log` in a Client Component prints in the terminal **and** in the browser.

### How a page reaches the browser

1. On the server, React renders the Server Components into the **RSC payload**: a compact description of the UI. It contains the rendered output, the places where Client Components go (with references to their JS files), and the props passed to them.
2. Next.js uses the payload and the Client Components to render **HTML**, so the user sees content immediately.
3. The browser downloads the JavaScript of the Client Components and **hydrates** them, which means attaching event handlers to the HTML that is already there.
4. **Later navigations** (via `<Link>`) fetch only the RSC payload of the new route, never a full HTML page. Layouts that did not change are kept.

### Why `"use client"` must not be added by default

- **The directive marks a boundary, not one file.** Everything that file imports goes into the browser bundle too. Mark a high component as client and most of the app ships as JavaScript, so it is slower to download and to hydrate.
- **You lose direct data access.** A Client Component cannot be `async`, so data must come from an API and a `useEffect`. That means extra round trips, loading spinners and request waterfalls. A Server Component simply does `await getProject(id)`.
- **Secrets and server code cannot go there.** `lib/data.ts` starts with `import "server-only"`. If a Client Component imports it, the build fails (see [the error catalogue](#23-a-catalogue-of-common-errors-reproduced)).
- **It is not a fix for browser APIs.** Client Components still render on the server, where `window` does not exist. Using it during render causes crashes or [hydration errors](#23-a-catalogue-of-common-errors-reproduced).

The rule this app follows is: **pages and layouts stay on the server and fetch the data; small leaf components that need state, effects, browser APIs or event handlers get `"use client"`.**

| Component | Type | Why |
|-----------|------|-----|
| `app/layout.tsx`, `app/projects/layout.tsx` | Server | Static structure + reading the project list |
| All `page.tsx` files | Server | `await` data from `lib/data.ts`, read `params`/`searchParams` |
| `loading.tsx`, `not-found.tsx` | Server | Plain markup |
| `NavLink` | Client | Needs `usePathname()` to know which link is active |
| `SearchBox` | Client | Reacts to typing (`onChange`), uses `useRouter` / `useSearchParams` |
| `NewTaskForm` | Client | Needs `useActionState` for the error message and the pending button |
| `ErrorPanel`, `error.tsx`, `global-error.tsx` | Client | Error boundaries must be Client Components (they receive the `retry` function) |
| Done/Reopen buttons | **Server** | A `<form action={serverAction}>` works without any client JavaScript |

### Crossing the boundary

- **Code crosses through imports.** Whatever a Client Component imports becomes client code.
- **Data crosses through props**, and props must be **serializable**: strings, numbers, plain objects, arrays, Dates, Promises and JSX. Functions cannot cross, with one exception: Server Actions cross as references. In this app, `page.tsx` passes `createTask.bind(null, project.id)` to `<NewTaskForm action={...}>`.
- **Server Components can be passed as `children`** to a Client Component. The sidebar in `app/projects/layout.tsx` renders `<NavLink>` (client) with server-rendered text inside (`{p.name} (2)`). `NavLink` receives the finished output, never the code that produced it.
- **Pass only what the client needs.** Props are written into the HTML/RSC payload, and anyone can read them in the page source.

## 4. Layouts and nested layouts

- The **root layout** (`app/layout.tsx`) is required and must render `<html>` and `<body>`. It holds the header and navigation for every page.
- A **nested layout** (`app/projects/layout.tsx`) wraps every route under `/projects`: the list, every project, and its 404 page. When you move from `/projects/website` to `/projects/mobile-app`, **only the page part is re-rendered**. The sidebar stays mounted and keeps any client state.
- Layouts **do not receive `searchParams`**, because they do not re-render when only the query string changes. Read search params in the page, or with `useSearchParams` in a Client Component.
- `metadata` can be exported from layouts and pages. The root sets `title: { default: "Task Board", template: "%s | Task Board" }`, and the projects layout sets `title: "Projects"`, so its tabs show "Projects | Task Board".
- `template.tsx` is the alternative to use when you **want** state to reset on every navigation, for example an enter animation. Search param changes do not remount a template.

## 5. Dynamic routes, params and search params

```tsx
// app/projects/[id]/page.tsx
export default async function ProjectPage({ params, searchParams }: PageProps<"/projects/[id]">) {
  const { id } = await params;                 // "website" for /projects/website
  const { show = "all" } = await searchParams;  // "done" for ?show=done
```

- **`params` and `searchParams` are Promises** (since Next.js 15) and must be awaited. Reading `params.id` without `await` gives `undefined` and logs an error (see [the catalogue](#23-a-catalogue-of-common-errors-reproduced)).
- **`PageProps<"/projects/[id]">` and `LayoutProps<"/projects">`** are global types that Next.js generates from the folder structure (`next dev`, `next build` or `next typegen`). They type `params` correctly with no manual interface, and need no import.
- Search param values have the type `string | string[] | undefined` (`?a=1&a=2` gives an array). The pages check them: `typeof q === "string"`, and `show` is checked against the 3 allowed values.
- **Reading `searchParams` makes a page dynamic** (rendered on every request), because the value only exists in a request.

| Where | How to read the URL |
|-------|---------------------|
| Server page | `params` / `searchParams` props (awaited). Use it when the URL decides **what data to load** |
| Client Component | `useParams()`, `useSearchParams()`, `usePathname()`. Use it when only the browser UI needs it |
| Event handler | `new URLSearchParams(window.location.search)`, so it does not cause re-renders |

**Search in this app** (`SearchBox`): typing calls `router.replace("/projects?q=...")` inside `startTransition`. The route re-renders on the server with the new `searchParams`, so `ProjectsPage` filters on the server. Because it is a transition, the old list stays on screen while the new one loads, the box shows "Searching...", and the input keeps focus (a change of search params does not remount the page). `replace` is used instead of `push` so that each keystroke does not add a history entry.

## 6. Navigation

| Tool | Where | Use for |
|------|-------|---------|
| `<Link href="...">` | Server or Client | Normal navigation. The default choice |
| `useRouter()` → `push`, `replace`, `back`, `refresh` | Client, in event handlers | Navigating from code, e.g. after typing |
| `redirect(url)` | Server Components, Server Actions, Route Handlers | Sending the user elsewhere during render or after a mutation |
| `permanentRedirect(url)` | Same as `redirect` | Permanent moves (308) |
| `redirects()` in `next.config.ts` / `proxy.ts` | Before rendering | Fixed redirects, checks before any page renders |

What `<Link>` gives over `<a>`:

- **Client-side transition.** No full page reload. Shared layouts stay, client state stays, and only the changed segments are fetched.
- **Prefetching** (production only). When a link enters the viewport, Next.js loads the target in the background. A static route is fully prefetched. For a dynamic route, it prefetches only up to the nearest `loading.tsx`, which is one more reason to add one.
- **Scroll handling.** Next.js scrolls to the top of the new page.

`redirect()` works by **throwing** a special error (see [section 19](#19-redirect-and-notfound-are-thrown-too)). Code after it never runs, and TypeScript knows this: the type of `show` narrows after the check in `[id]/page.tsx`.

`instrumentation-client.ts` logs every navigation, which shows the difference between `push` (link click) and `replace` (search box):

```
[browser] Navigation (push) to /projects (instrumentation-client.ts:10:11)
[browser] Navigation (replace) to /projects?q=mo (instrumentation-client.ts:10:11)
```

## 7. Loading UI and streaming

`loading.tsx` wraps the page in `<Suspense fallback={<Loading />}>`. What happens on a request:

1. The server sends the layouts and the loading skeleton **immediately**, starting the HTTP response with status 200.
2. The page keeps rendering (here: the 500–700 ms fake delay in `lib/data.ts`).
3. When it is done, the server **streams** the real content into the same response, and React swaps it in.

On client navigation the skeleton appears at once (it was prefetched), and the shared layouts stay interactive.

Things to know:

- A layout blocks its own segment's `loading.tsx`. That is why the sidebar data comes from `getProjects()` without delay, and the slow `searchProjects()` runs only in the page.
- Finer-grained streaming uses `<Suspense>` directly around one slow component instead of the whole page.
- **The status code is sent with the first byte.** Once the skeleton has been streamed, a later `notFound()` or `redirect()` cannot change the 200 anymore. See [section 19](#19-redirect-and-notfound-are-thrown-too) for what Next.js does instead.

## 8. Server Actions (form mutations)

A Server Action is an `async` function marked with `"use server"`. Next.js never sends its code to the browser. Instead, the compiler gives the browser an **ID**, and calling the function sends a `POST` to the current page with that ID. The function runs on the server, and the response carries both its return value and the re-rendered page.

```ts
// lib/actions.ts
"use server";

export async function createTask(projectId: string, _prev: FormState, formData: FormData) {
  const title = String(formData.get("title") ?? "").trim();
  if (title.length < 3 || title.length > 80) {
    return reject(projectId, title, "Title must be 3 to 80 characters.");  // expected error -> returned
  }
  // ... not found / duplicate checks ...
  addTask(project, title);
  log("info", "task_created", { project: projectId, title });
  revalidatePath("/", "layout");   // refresh every page that shows tasks
  return {};
}
```

```tsx
// app/ui/new-task-form.tsx
"use client";
const [state, formAction, pending] = useActionState(action, {});
<form action={formAction}>
  <input name="title" defaultValue={state.title} ... />
  <button disabled={pending}>{pending ? "Adding..." : "Add task"}</button>
  {state.error && <p aria-live="polite">{state.error}</p>}
</form>
```

The full flow when you click "Add task":

1. React collects the form into `FormData` and calls `formAction` inside a transition, so `pending` becomes `true`.
2. The browser sends `POST /projects/website` with a `Next-Action: <id>` header.
3. On the server, `createTask("website", previousState, formData)` runs. `"website"` was bound on the server with `createTask.bind(null, project.id)`.
4. `revalidatePath("/", "layout")` marks all pages as stale, so Next.js re-renders the **current** route in the same response.
5. The browser gets one response with the new state (`{}` or `{ error, title }`) and the new UI: the task list, and the sidebar counts in the layout.
6. After a successful action, React resets the form. On an error the action returns the typed title, and `defaultValue={state.title}` puts it back.

The Done/Reopen buttons show the other style. A `<form action={toggleTask.bind(null, project.id, task.id)}>` lives directly in the Server Component, with no Client Component and no `useState`.

**Progressive enhancement:** both forms also work with JavaScript turned off. In that case the HTML contains hidden `$ACTION_...` fields, and the browser does a normal form POST. This was verified with `curl` against the production build: the invalid, duplicate and valid titles all gave the expected result.

Rules and security:

| Rule | Why |
|------|-----|
| Every exported value in a `"use server"` file must be an `async` function | Each export becomes a public endpoint. A non-async export is a build error |
| **Validate inputs in the action**, not only in the form (`required`, `maxLength`) | Anyone can POST to the action directly. The 3-character minimum is checked only on the server, so it is visible in the UI |
| **Bound arguments are visible and can be changed.** The task id from `.bind()` is in the page HTML as plain JSON | `toggleTask` looks the task up again and throws if it does not exist |
| Check authentication and authorization inside the action | Hiding a button is not security (Day 7 lesson, same here) |
| Next.js compares the `Origin` and `Host` headers | A cross-site POST is rejected (CSRF protection, shown in [section 22](#22-errors-in-server-actions)) |
| Body limit is 1 MB by default | `experimental.serverActions.bodySizeLimit` to change it |
| Actions run one at a time per browser tab | Do not use them for parallel data loading. Fetch in Server Components instead |

**Expected errors are returned, not thrown.** "Title too short" or "duplicate" are normal results that the form should show. Throwing is for bugs and outages, which go to the error boundary (part 3).

After a mutation, choose how to refresh:

| Function | Effect |
|----------|--------|
| `revalidatePath(path, type?)` | Invalidates cached pages for a path. `"/", "layout"` = everything. Used here because `/` is a static page |
| `refresh()` | Re-renders the current route only, without touching the cache |
| `updateTag(tag)` / `revalidateTag(tag, profile)` | For tagged cache entries (Cache Components) |
| `redirect(url)` | Navigates after the mutation. Call `revalidatePath` **before** it, because nothing after `redirect` runs |

## 9. Data fetching and rendering modes

- **Server Components fetch directly**: `const project = await getProject(id)`. There is no `useEffect` and no API route in between. Independent data is fetched in parallel with `Promise.all`, as on the dashboard.
- `fetch()` results are **not cached** by default (since Next.js 15).
- **Static vs dynamic** is decided per route at build time and printed by `next build`:

```
Route (app)
┌ ○ /
├ ○ /_not-found
├ ƒ /projects
└ ƒ /projects/[id]

○  (Static)   prerendered as static content
ƒ  (Dynamic)  server-rendered on demand
```

`/` reads no request data, so it is prerendered at build time. The Server Actions call `revalidatePath`, so it is regenerated after every change. The `/projects` routes read `searchParams`, so they render on every request. `cookies()`, `headers()`, `connection()` and uncached data make a route dynamic too.

- Next.js 16 adds an opt-in caching model, **Cache Components** (`cacheComponents: true` + `"use cache"` + `cacheLife`/`cacheTag`), which lets one page mix cached and request-time parts. It is not enabled here, because the task is about the fundamentals.
- **Client-side fetching** (SWR, TanStack Query, `fetch` in an effect) is still the right tool for data that depends on browser-only state or changes every few seconds (polling, live updates).

### The in-memory store

`lib/data.ts` keeps the projects in a module variable stored on `globalThis`. In development, files are re-evaluated on every edit, and route bundles are separate, so a plain `let` could give each route its own copy or reset it. `globalThis` keeps one copy per server process. The data resets on restart, and two server processes would not share it, so this is fine for a demo and wrong for production. That is why the next days add a real backend.

## 10. Client-side state

| Kind of state | Where it lives in this app |
|---------------|----------------------------|
| Data from the server (projects, tasks) | Server Components. Re-rendered after mutations, never copied into `useState` |
| Shareable UI state (search text, filter tab) | **The URL** (`?q=`, `?show=`). Survives reload and back/forward, and can be bookmarked |
| Form result and pending flag | `useActionState` in `NewTaskForm` |
| "Is a navigation running?" | `useTransition` in `SearchBox` |
| Which link is active | Derived from `usePathname()`, not stored |

No global store (Redux, Zustand, Context) is needed. When it is, a context provider must be a Client Component that wraps `{children}`, as deep in the tree as possible.

---

# Notes, part 2: logging, what prints where

## 11. The two consoles

A Next.js app runs in two places, so there are two places to look:

| Code | Where `console.*` output appears |
|------|----------------------------------|
| Server Component, layout, page | **Terminal** running `next dev` / `next start` |
| Server Action, `lib/data.ts`, `instrumentation.ts` | **Terminal** |
| Client Component, first render of a page visit | **Terminal** (server render) **and** browser |
| Client Component, event handlers, effects, re-renders | **Browser console** |
| `instrumentation-client.ts` | **Browser console** |
| Browser console, with `logging.browserToTerminal` | Also the **terminal**, prefixed with `[browser]` and the file:line (development only) |

In development, React also **replays server errors in the browser console**. The stack frames of such entries start with `about://React/Server/...`, so you can see a Server Component failure without switching to the terminal.

## 12. Reading the development terminal

This is real output from `npm run dev` while clicking through the app. The test runs used port 3100 instead of the default 3000.

```
▲ Next.js 16.5.1 (Turbopack)
- Local:         http://localhost:3100
✓ Ready in 290ms
[app] server_started runtime="nodejs"                                       ← instrumentation.ts register()

 GET / 200 in 423ms (next.js: 237ms, application-code: 187ms)              ← one line per request
[browser] Navigation (push) to /projects (instrumentation-client.ts:10:11)  ← forwarded browser log
 GET /projects 200 in 553ms (next.js: 10ms, application-code: 543ms)
 GET /projects?q=mo 200 in 524ms (next.js: 2ms, application-code: 522ms)

[app] task_rejected project="website" reason="Title must be 3 to 80 characters."
 POST /projects/website 200 in 29ms (next.js: 17ms, application-code: 12ms)
  └─ ƒ createTask("website", {}, {}) in 1ms lib/actions.ts                  ← Server Function call

[app] task_created project="website" title="Ship the beta"
 POST /projects/website 200 in 744ms (next.js: 1.1ms, application-code: 743ms)
  └─ ƒ createTask("website", {"error":"A task with this title already exists.","title":"Write the FAQ"}, {}) in 2ms lib/actions.ts
```

How to read it:

- **`GET /projects 200 in 553ms`** is the method, path, status and total time. The line is written when the response **ends**, so your own logs from that request appear **above** it.
- **`next.js: 10ms`** is the framework's share, including **compiling the route on first visit** (dev compiles routes on demand, which is why the first `/` took 237 ms). **`application-code: 543ms`** is the time spent in your components and data functions. Here that is the fake 500 ms delay in `searchProjects()`. A slow request with a big `application-code` share means your code or data is slow, not Next.js.
- **`└─ ƒ createTask(...) in 1ms lib/actions.ts`** is a Server Action call: its name, arguments, duration and file. `FormData` prints as `{}`. The second argument is the **previous** form state (from `useActionState`), which is why the duplicate-title call shows the earlier error. The 744 ms request vs the 2 ms action shows that the action was fast and the time went into re-rendering the page (the 700 ms delay in `getProject`) for the response.
- **`[browser] ...`** lines come from the browser, forwarded because `next.config.ts` sets `logging.browserToTerminal: true`. Each one ends with the source file and line.
- **`[app] ...`** lines are this app's own logs (`lib/log.ts`).
- Lines starting with **`⨯`** are errors (see [section 21](#21-the-life-of-a-server-error-step-by-step)).

## 13. Configuring development logging (`logging` in `next.config.ts`)

| Option | Default | What it does |
|--------|---------|--------------|
| `logging.fetches.fullUrl` | `false` | Print the full URL of each server `fetch()` (with cache HIT/MISS) |
| `logging.fetches.hmrRefreshes` | `false` | Also log fetches served from the hot-reload cache |
| `logging.serverFunctions` | `true` | The `└─ ƒ action(args) in Xms` lines |
| `logging.incomingRequests` | `true` | The `GET /path 200 in Xms` lines. `{ ignore: [/regex/] }` hides some (e.g. health checks), `false` hides all |
| `logging.browserToTerminal` | `'warn'` | Forward browser `console.*` to the terminal: `'error'`, `'warn'` (warnings and errors), `true` (everything), `false` |
| `logging: false` | | Turn off all of the above |

This app sets `browserToTerminal: true`, so the navigation logs and client errors appear in the terminal next to the server logs. The cost is some noise, such as React's "Download the React DevTools" message.

**All of these options affect development only.**

## 14. Logging in production (`next start`)

Real output of `npm start` while the same pages were used:

```
▲ Next.js 16.5.1
- Local:         http://localhost:3100
✓ Ready in 105ms
[app] server_started runtime="nodejs"
[app] task_rejected project="website" reason="Title must be 3 to 80 characters."
⨯ Error: Legacy API timed out while loading "legacy-import"
    at /…/day-10/.next/server/chunks/ssr/_1s-hy18irthry._.js:1:2449
  digest: '2143576839'
}
[app] request_failed digest="2143576839" message="Legacy API timed out while loading \"legacy-import\"" method="GET" path="/projects/legacy-import" route="/projects/[id]" type="render"
```

Differences from development:

- **There are no request lines.** `next start` does not log `GET /path 200`. Access logs come from the platform or reverse proxy (Nginx, Vercel, a load balancer), or from your own instrumentation.
- **No Server Action lines and no `[browser]` lines.**
- **Stack traces point to compiled chunks** (`.next/server/chunks/...`), not to `lib/data.ts:67`. This is why the **digest** and your own structured logs (route, path, message) matter in production. `next build --debug-prerender` builds with readable server code and source maps, for debugging build-time errors only.
- `console.*` calls in your code and **errors (`⨯`) are still printed.**

## 15. The app's own logger (`lib/log.ts`)

```ts
export function log(level: Level, event: string, fields: Record<string, unknown> = {}) {
  const pairs = Object.entries(fields)
    .filter(([, value]) => value !== undefined)
    .map(([key, value]) => `${key}=${JSON.stringify(value)}`);
  console[level](["[app]", event, ...pairs].join(" "));
}
```

This is the same `event key=value` style as the Day 7–9 audit logs. A fixed event name makes lines easy to grep, and `JSON.stringify` quotes values, so a title with spaces stays one field.

| Event | Level | Logged by |
|-------|-------|-----------|
| `server_started` | info | `register()` in `instrumentation.ts`, once per server process |
| `task_created` | info | `createTask` |
| `task_rejected` | warn | `createTask` validation (expected error, with the reason) |
| `task_toggled` | info | `toggleTask` |
| `request_failed` | error | `onRequestError` in `instrumentation.ts`, for every server error |

A real project would send the same fields to a logging library (pino, winston) or a service. The structure is what matters: event name, level, ids, never secrets.

## 16. Instrumentation: `instrumentation.ts` and `instrumentation-client.ts`

These two files in the project root are the official hooks for monitoring tools (Sentry, OpenTelemetry, Datadog and others).

### Server: `instrumentation.ts`

```ts
export function register() {
  log("info", "server_started", { runtime: process.env.NEXT_RUNTIME });
}

export const onRequestError: Instrumentation.onRequestError = (error, request, context) => {
  const err = error instanceof Error ? error : new Error(String(error));
  log("error", "request_failed", {
    digest: "digest" in err ? err.digest : undefined,
    message: err.message,
    method: request.method,
    path: request.path,
    route: context.routePath,
    type: context.routeType,
  });
};
```

- **`register()`** runs **once** when a server instance starts, before it handles requests. This is where tracing or monitoring SDKs are initialized. `process.env.NEXT_RUNTIME` is `"nodejs"` or `"edge"`.
- **`onRequestError(error, request, context)`** runs for **every error the server catches**: rendering, Route Handlers, Server Actions and Proxy. It receives:
  - `error`: typed `unknown`. For rendering errors it carries a `digest`.
  - `request`: `{ path, method, headers }`.
  - `context`:
    - `routerKind`: App or Pages Router.
    - `routePath`: the route **file** pattern, e.g. `/projects/[id]`.
    - `routeType`: `render`, `route`, `action` or `proxy`.
    - `renderSource`: which render stage failed.
    - `revalidateReason`: why a revalidation ran, if it was one.
- Next.js **already prints the error itself** (the `⨯` lines). `onRequestError` does not replace that. It is the place to **send** the error somewhere, with the context attached. If the hook does async work (a `fetch` to a reporting service), `await` it.
- Observed values: a failing page render gives `type="render" route="/projects/[id]"`. A Server Action that throws, called by the JavaScript client, gives `type="action"`.

### Browser: `instrumentation-client.ts`

```ts
window.addEventListener("error", (event) => { console.error("Global error event:", event.message); });
window.addEventListener("unhandledrejection", (event) => { console.error("Unhandled promise rejection:", event.reason); });

export function onRouterTransitionStart(url: string, navigationType: "push" | "replace" | "traverse") {
  console.info(`Navigation (${navigationType}) to ${url}`);
}
```

- The file runs **after the HTML loads and before React hydrates**, so the listeners are in place before any component code runs. Next.js warns in development if it takes longer than 16 ms.
- The two `window` listeners catch what **error boundaries cannot**: errors in event handlers, timers and unawaited promises.
- `onRouterTransitionStart` fires at the start of every App Router navigation. `push` is a link or `router.push`, `replace` is `router.replace`, and `traverse` is back/forward. This is the hook for analytics page views and for navigation breadcrumbs in an error tracker.

## 17. Debugging tools

- **Next.js DevTools** (development only). The round **N** button in the bottom-left corner turns into a red **"1 Issue"** badge when something fails. Clicking it opens the error overlay, which has:
  - the error message and its type (`Runtime Error`, from the `Server`), with a source-mapped code frame and **Open in Editor**;
  - **Copy Error Info**, a link to the docs, and a Node.js icon that copies a URL for attaching Chrome DevTools to the server;
  - the call stack, with framework frames hidden behind "Show ignore-listed frames", and **Caused by** for errors that wrap another error.

  The menu also shows the bundler, whether the route is Static or Dynamic, and **Route Info**, which can preview the `loading`, `error` and `not-found` UI of the current route.

![The error boundary in development, with the DevTools "1 Issue" badge](docs/dev-error-boundary.png)

![The DevTools error overlay with the source frame of the server error](docs/dev-overlay.png)

- **Server debugger.** `npm run dev -- --inspect`, then open `chrome://inspect` (or use VS Code's "Next.js: debug server-side" launch config). Breakpoints and `debugger;` work in Server Components and Server Actions.
- **Browser DevTools.** For Client Components, set breakpoints in the Sources tab. The **React DevTools** extension can force error and Suspense boundaries on, to test `error.tsx` and `loading.tsx` without breaking anything.
- **Build problems.**
  - `next build --debug-prerender` gives readable stack traces for prerender errors.
  - `next build --debug-build-paths="app/page.tsx"` builds only some routes.
  - `next info` prints the versions to attach to a bug report.
- **Slow requests.** `experimental.requestInsights` adds a timeline of each request (compile, render, fetches) to DevTools, plus a CLI command, `next experimental-request-insights`. It is experimental, so it is not enabled here.

---

# Notes, part 3: errors, and how Next.js handles them

## 18. Two kinds of errors

The official docs split errors into two groups, and the code treats them very differently:

| | Expected errors | Unexpected errors (exceptions) |
|-|-----------------|--------------------------------|
| Examples here | title too short, duplicate title, unknown project id, bad `?show=` | the legacy API timing out, a bug, a tampered Server Action |
| How to produce them | **return** a value (`{ error }`), call `notFound()` or `redirect()` | **throw** an `Error` |
| Who handles them | your component (`state.error`), `not-found.tsx`, the redirect target | the nearest `error.tsx` boundary |
| Logged as an error by Next.js | no (log them yourself if useful, like `task_rejected`) | yes (`⨯ Error ...`) + `onRequestError` |

Do not use `try/catch` + `throw` for validation. Return the problem as data. Do not swallow real failures in `try/catch` either: let them reach the boundary, where the user gets a fallback UI and the error is logged.

## 19. `redirect()` and `notFound()` are thrown too

`redirect()`, `permanentRedirect()`, `notFound()`, `forbidden()` and `unauthorized()` stop rendering by **throwing a special error** that Next.js catches and turns into the right response. Because they are thrown:

- **Do not call them inside a `try` block.** The `catch` swallows them. This was reproduced:

  ```tsx
  try {
    redirect("/projects");
  } catch (error) {
    console.error("caught:", error);   // terminal: caught: Error: NEXT_REDIRECT ... digest: 'NEXT_REDIRECT;replace;/projects;307;'
  }
  return <p>still here</p>;            // the page renders, and no redirect happens
  ```

  Call them outside the `try`, or start the `catch` with `unstable_rethrow(error)` from `next/navigation`, which re-throws Next.js's own errors and leaves yours.
- Error boundaries (`error.tsx`, `catchError`) let these errors pass, so `notFound()` reaches `not-found.tsx` even with an `error.tsx` in between.

**Status codes depend on streaming.** These were measured against the production build:

| Request | Status | What the browser gets |
|---------|--------|-----------------------|
| `/nope` (no such route) | **404** | Root `not-found.tsx`, decided before any rendering |
| `/projects/nope` → `notFound()` | **200** | `not-found.tsx` + `<meta name="robots" content="noindex"/>` |
| `/projects/website?show=bogus` → `redirect()` | **200** | `<meta http-equiv="refresh" content="1;url=/projects/website">`, and the client router replaces the URL at once |
| `/projects/legacy-import` (throws) | **200** | Loading skeleton, then the error UI rendered in the browser |

The `[id]` route has a `loading.tsx`, so the response had already started with status 200 when the page called `notFound()` or `redirect()`. Next.js cannot change a status that was already sent. It adds `noindex`, so search engines do not index the 404 UI, and it performs the redirect on the client. To get a real 404/307, do the check **before streaming starts**: in `proxy.ts` (it replaces `middleware.ts` in v16), in `next.config.ts` redirects, or in a route without `loading.tsx`.

## 20. Error boundaries: `error.tsx`, `global-error.tsx`, `catchError`

```tsx
// app/projects/[id]/error.tsx
"use client";
export default function ProjectError(props: { error: unknown; retry: () => void }) {
  return <ErrorPanel title="This project could not be loaded" {...props} />;
}
```

- `error.tsx` **must be a Client Component**, because it is a React error boundary and receives functions.
- Props (Next.js 16.3+):
  - **`error: unknown`**: narrow it with `instanceof Error` before reading `.message` or `.digest`.
  - **`retry()`**: **re-fetches** the segment from the server and renders it again. This is what recovers from a server failure, as with the legacy project.
  - **`reset()`**: only clears the error state without re-fetching. It cannot fix a Server Component error. Tutorials for Next.js 13–15 use `reset`; in 16.2 `retry` was added as `unstable_retry`, and it became stable in 16.3.
- **Nesting.** An error goes to the **nearest** `error.tsx` above it. Here, a project error is caught by `app/projects/[id]/error.tsx`, so the header and sidebar keep working. Any other page error goes to `app/error.tsx`, so the header keeps working. An error in the root layout itself goes to `app/global-error.tsx`, which must render its own `<html>` and `<body>` because it replaces the root layout, and gets no global CSS unless it imports it (it does here).
- **`catchError(Fallback)`** from `next/error` (stable since 16.3) builds a boundary component that can wrap **any part of a page** rather than a whole route segment. For example, it could protect one widget on the dashboard so that a failing widget does not take down the page. It handles `retry`, ignores `redirect`/`notFound` errors, and resets on navigation.
- **What boundaries do NOT catch:**
  - errors in event handlers (`onClick`);
  - errors in `setTimeout` or an unawaited promise;
  - errors after rendering.

  Catch those yourself (`try/catch` + `useState`) and report them. The `window` listeners in `instrumentation-client.ts` log anything left uncaught. An error thrown inside `startTransition` **does** reach the boundary.
- In development, React StrictMode runs effects twice, so the `console.error` in `ErrorPanel` prints twice. In production it prints once.

## 21. The life of a server error, step by step

This is exactly what happened when `/projects/legacy-import` failed, observed in both development and production.

1. **The throw.** `getProject()` throws `Error("Legacy API timed out ...")` while `ProjectPage` renders on the server.
2. **Next.js logs it** in the terminal as `⨯ Error: ...`, with a **digest**.
   - In development the log has a source-mapped stack and a code frame pointing at `lib/data.ts:67`.
   - In production the stack points at compiled chunks.

   The digest is a short hash (`2143576839`) built from the error, so the same failure gets the same id.
3. **`onRequestError` runs.** Our hook prints `[app] request_failed digest="2143576839" ... route="/projects/[id]" type="render"`.
4. **The response cannot become a 500**, because the skeleton from `loading.tsx` was already sent with 200. React sends an instruction to render that part in the browser instead, plus the error in the RSC payload:
   - **development:** the real message;
   - **production:** **only the digest**. The message could contain secrets, SQL or file paths, so it is never sent to the browser.
5. **In the browser**, React renders that segment, the error is thrown again inside it, and the **nearest `error.tsx` renders**. React also logs the error in the browser console:
   - **development:** an extra global `error` event, which our listener printed as `Switched to client rendering because the server rendering errored`;
   - **production:** `Minified React error #441`. That is React's generic "the Server Components render failed, see the digest" message, which you can decode at react.dev/errors/441.
6. **What the user sees:** "This project could not be loaded", with **Error ID: 2143576839**, the same number as in the server log.
7. **Support**: the user reports the Error ID → search the server logs for `digest="2143576839"` → the `request_failed` line has the full message, route, path and time.
8. **Recovery:** "Try again" calls `retry()`, which fetches the segment again. The next load succeeds, and the project appears without a full page reload.

| | Development | Production |
|-|-------------|------------|
| `error.message` in the browser | the original message | generic React #441 text |
| `error.digest` | yes | yes (the only link to the server log) |
| Terminal stack | source-mapped, with a code frame | compiled chunk paths |
| Error overlay / "1 Issue" badge | yes | no |
| `onRequestError` | runs | runs |

## 22. Errors in Server Actions

| What happens | Result (verified) |
|--------------|-------------------|
| The action **returns** `{ error }` | Status 200. `useActionState` gets the object, and the form shows the message. Nothing is logged as an error |
| The action **throws** (request in the JS client's format: `Next-Action` header) | Status **500**. The response body is RSC data, `1:E{"digest":"821090466"}`, so the message is not sent. Terminal: `⨯ Error: Task not-a-real-task not found ...` and `request_failed ... type="action"`. The browser then re-throws it into the nearest `error.tsx`. That last part is documented behavior; the run sent the request with `curl` |
| The action **throws** (no-JS form POST) | Status 500 with the error page. `onRequestError` reports it as `type="render"`, because the page is rendered for the response |
| POST from another site | Terminal: x-forwarded-host header with value localhost:3100 does not match origin header with value evil.example from a forwarded Server Actions request. Aborting the action. Then `⨯ Error: Invalid Server Actions request.`, and the action does not run |
| An old browser tab calls an action after a new deploy | `Failed to find Server Action`. Action ids change between builds. Ask the user to reload. Self-hosted multi-server setups need the same build and `NEXT_SERVER_ACTIONS_ENCRYPTION_KEY` everywhere |

The tampered request above sent a fake task id through the bound arguments. `toggleTask` refused it because it looks the task up again instead of trusting the client.

## 23. A catalogue of common errors (reproduced)

Each of these was **reproduced on Next.js 16.5.1** by adding a small broken route to a copy of this app. The quoted text is what Next.js or React printed.

| Mistake | When / where it shows | Message | Fix |
|---------|----------------------|---------|-----|
| `useState` (or any hook) in a Server Component | Compile error, terminal + overlay, page 500 | You're importing a module that depends on `useState` into a React Server Component module. This API is only available in Client Components… | Move the stateful part into a child file with `"use client"`, and keep the page on the server |
| Passing `onClick` from a Server Component to a Client Component | Server render, 500 + digest | Event handlers cannot be passed to Client Component props. | Define the handler inside the Client Component, or pass a Server Action (`action` prop) |
| `"use client"` on an `async` component | Browser console only (server still returns 200) | `<Page>` is an async Client Component. Only Server Components can be async at the moment. | Remove `"use client"` (fetch on the server), or remove `async` and pass the data as props |
| Reading `params.id` without `await` | Terminal error, page renders with an empty value | Route "/lab/sync-params/[id]" used `params.id`. `params` is a Promise and must be unwrapped with `await` or `React.use()` before accessing its properties. | `const { id } = await params` (or `use(params)` in a Client Component) |
| `Math.random()` / `Date.now()` / `window` checks in a Client Component's render | Browser + terminal (`[browser]`), after hydration | Hydration failed because the server rendered text didn't match the client. As a result this tree will be regenerated on the client. | Render the same thing on server and client. Compute random/time values on the server and pass them as props, or set them in `useEffect`. Also check for invalid HTML nesting (`<p>` inside `<p>`) and browser extensions |
| Importing `lib/data.ts` (`server-only`) into a Client Component | Compile error with an **import trace** | You're importing a module that depends on "server-only" into a React Client Component module. | Keep the import on the server. Pass the data as props, or call a Server Action |
| Exporting a non-function from a `"use server"` file | Compile error | Only async functions are allowed to be exported in a "use server" file. | Move constants and types to a normal module (type exports are allowed) |
| `redirect()` inside `try/catch` | **No error at all**: the redirect silently does not happen | `caught: Error: NEXT_REDIRECT` (from our own `console.error`) | Call it after the `try`, or `unstable_rethrow(error)` first in the `catch` |
| `useSearchParams()` in a static page without `<Suspense>` | `next build` fails (dev works!) | useSearchParams() should be wrapped in a suspense boundary at page "/lab/search". | Wrap the component in `<Suspense>`, or read `searchParams` in the page (this app's `/projects` page is dynamic because it does) |
| A thrown error in production | Browser console | Minified React error #441 | Expected. Match `error.digest` to the server log |

Others from the official error pages (`https://nextjs.org/docs/messages/...`) that are common at this stage:

- **Missing root layout tags**: the root layout must render `<html>` and `<body>`.
- **`createContext` in a Server Component**: context providers must be Client Components.
- **Application error: a client-side exception has occurred**: a production crash in the browser that no error boundary caught. The browser console has the details.
- **Dynamic server usage**: `cookies()`/`headers()` called outside the render's call stack (e.g. inside `setTimeout`) during a build.
- **Threw `undefined`**: `throw` something that is not an `Error`. Always `throw new Error("...")` so there is a message and a stack.
- **Element type is invalid**: often `Menu.Item`-style compound components used across the server/client boundary. Use named exports instead.

Every error page in the overlay links to its explanation. The same pages are in `node_modules/next/dist/docs/messages/`.

## 24. Checklist for handling errors in a Next.js app

1. Return expected errors from Server Actions and show them with `useActionState`. Log them at `warn` if they matter.
2. Call `notFound()` for missing records, and give the segment its own `not-found.tsx` so the layout stays.
3. Put an `error.tsx` where a failure should leave the surrounding UI usable (here, the project segment), plus one at the root and a `global-error.tsx`.
4. Show the **digest** to the user, never `error.message` (in production it is generic anyway).
5. Report server errors from `onRequestError` with the digest, route, path and type. Report browser errors from `instrumentation-client.ts`.
6. Never put `redirect()`/`notFound()` in a `try` block without `unstable_rethrow`.
7. Treat every Server Action as a public POST endpoint: validate, authorize, re-read data, never trust bound arguments.
8. Remember that streaming fixes the status at 200. Do real 404/redirect checks before streaming if status codes matter.

---

## Hands-on results

| Check | Result |
|-------|--------|
| `npm run lint` | clean |
| `npm run typecheck` | clean |
| `npm run build` | `/` static, `/projects` and `/projects/[id]` dynamic |
| Headless browser walkthrough (dev) | Every check below passed. The browser was Playwright's Chromium |
| — Navigation and loading | Active link highlighted in the header and sidebar. Skeleton shown on navigation |
| — Search | Filters to 1 card and keeps the input focused. History entries are replaced |
| — Add-task form | "ab" is rejected and the input is kept. A duplicate title is rejected. A valid title is added and the input reset |
| — Done and filters | Done toggles the task. The `done` tab shows the right rows. `?show=bogus` redirects |
| — Legacy project | The error panel appears with the sidebar still visible, and Try again recovers |
| — Unknown project and URL | The unknown project shows the nested 404, and an unknown URL gets a real 404 |
| — Activity | The dashboard lists the changes |
| Production server via `curl` | Statuses as in [section 19](#19-redirect-and-notfound-are-thrown-too). No-JS form posts work. A cross-origin action is rejected. A tampered task id fails with digest-only output |
| Common mistakes | The 9 cases in [section 23](#23-a-catalogue-of-common-errors-reproduced) were reproduced, and the temporary routes deleted afterwards |

## Coming from FastAPI (Days 6–9)

| FastAPI | Next.js App Router |
|---------|--------------------|
| `@router.get("/users/{user_id}")` | `app/users/[id]/page.tsx` (UI) or `app/users/[id]/route.ts` (JSON API) |
| Path/query parameters with types | `params` / `searchParams` (Promises, strings, validate yourself) |
| `POST` endpoint + Pydantic body | Server Action + `FormData` (validate yourself, or with a schema library like zod) |
| `HTTPException(404)` | `notFound()` |
| `RedirectResponse` | `redirect()` |
| Exception handler mapping errors to status codes (Day 8) | `error.tsx` boundaries + `onRequestError` |
| Uvicorn access log | `next dev` request lines (development only) |
| 422 with field errors | Return `{ error }` from the action and show it with `useActionState` |
| Dependency injection, `Depends(get_db)` | Plain imports of a server-only data module (`lib/data.ts`) |

## Resources

Official documentation (also bundled in `node_modules/next/dist/docs/`):

- [App Router](https://nextjs.org/docs/app) and [Project structure](https://nextjs.org/docs/app/getting-started/project-structure)
- [Server and Client Components](https://nextjs.org/docs/app/getting-started/server-and-client-components) and [The Server and Client Boundary](https://nextjs.org/docs/app/guides/server-and-client-boundary)
- [Layouts and Pages](https://nextjs.org/docs/app/getting-started/layouts-and-pages), [layout.js](https://nextjs.org/docs/app/api-reference/file-conventions/layout), [template.js](https://nextjs.org/docs/app/api-reference/file-conventions/template)
- [Linking and Navigating](https://nextjs.org/docs/app/getting-started/linking-and-navigating), [redirect](https://nextjs.org/docs/app/api-reference/functions/redirect)
- [loading.js](https://nextjs.org/docs/app/api-reference/file-conventions/loading) and [Streaming](https://nextjs.org/docs/app/guides/streaming)
- [Error Handling](https://nextjs.org/docs/app/getting-started/error-handling), [error.js](https://nextjs.org/docs/app/api-reference/file-conventions/error), [catchError](https://nextjs.org/docs/app/api-reference/functions/catchError), [unstable_rethrow](https://nextjs.org/docs/app/api-reference/functions/unstable_rethrow)
- [Mutating Data](https://nextjs.org/docs/app/getting-started/mutating-data), [Server Actions](https://nextjs.org/docs/app/guides/server-actions), [Forms](https://nextjs.org/docs/app/guides/forms)
- [logging](https://nextjs.org/docs/app/api-reference/config/next-config-js/logging), [Instrumentation](https://nextjs.org/docs/app/guides/instrumentation), [instrumentation.js](https://nextjs.org/docs/app/api-reference/file-conventions/instrumentation), [instrumentation-client.js](https://nextjs.org/docs/app/api-reference/file-conventions/instrumentation-client)
- [Debugging](https://nextjs.org/docs/app/guides/debugging), [DevTools](https://nextjs.org/docs/app/guides/devtools), [Error messages](https://nextjs.org/docs/messages)
- [Upgrading to Next.js 16](https://nextjs.org/docs/app/guides/upgrading/version-16): what changed (async request APIs, `proxy.ts`, Turbopack by default, `next lint` removed)

Tutorial and videos:

- [Next.js Learn: Dashboard App course](https://nextjs.org/learn/dashboard-app), the official interactive course
- [Vercel on YouTube](https://www.youtube.com/@VercelHQ), with official App Router walkthroughs
- [Theo (t3.gg) on YouTube](https://www.youtube.com/@t3dotgg), opinionated videos on Server/Client boundaries

Guides:

- Lee Robinson (Vercel), [Common mistakes with the Next.js App Router and how to fix them](https://vercel.com/blog/common-mistakes-with-the-next-js-app-router-and-how-to-fix-them)
- Josh Comeau, [Making Sense of React Server Components](https://www.joshwcomeau.com/react/server-components/)
- React docs: [Server Components](https://react.dev/reference/rsc/server-components), [`'use client'`](https://react.dev/reference/rsc/use-client), [`useActionState`](https://react.dev/reference/react/useActionState), [error boundaries](https://react.dev/reference/react/Component#catching-rendering-errors-with-an-error-boundary), [error #441](https://react.dev/errors/441)

Older videos and blog posts often show the Pages Router (`pages/`, `getServerSideProps`) or Next.js 13–15 APIs: `reset` instead of `retry`, synchronous `params`, `middleware.ts` instead of `proxy.ts`. Check the version against the docs above before copying code.

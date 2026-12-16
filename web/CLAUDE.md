# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
npm install       # install dependencies
npm run dev        # start Vite dev server with HMR
npm run build       # tsc -b (type-check via project references) then vite build
npm run lint         # eslint .
npm run preview       # serve the production build locally
```

There is no test suite configured in this repo. To type-check only, run `npx tsc -b`.

## Runtime configuration

The app is **not** configured via `.env` files at runtime for its main data flows — it fetches
`public/secrets.cfg` (a local, gitignored JSON file — see `secrets.cfg` for the shape) on startup in
`App.tsx` to get `chart_service_url` and `cloud_storage_url`. Every data-fetching component receives
`baseUrl` (from `cloud_storage_url`) as a prop rather than importing a shared client, and builds its
request URL by appending an endpoint path and a `ticker` query param directly.

`src/lib/api.ts` (`ApiClient`, `createUploadSignedUrl`, `listObjects`) and `VITE_API_BASE_URL` are a
**separate**, currently-unused code path used only by `src/pages/ApiExplorer.tsx` and
`src/pages/StorageManager.tsx` — these pages plus `src/pages/Dashboard.tsx` are wired up with
`react-router-dom` but are not mounted from `App.tsx`'s actual render tree (which renders the main
picks/chart UI directly, no router). Don't assume routing is active for the main app.

## Architecture

- **Single main view, not routed.** `App.tsx` owns almost all state (`ticker`, `period`, `interval`,
  `secrets`, chart image state) and composes the page top-to-bottom: `MarketAverages` → `PicksHistory`
  → `CurrentPicks` → `CompanyInfo` → chart controls/image → three `DataTable` instances (quarterly
  earnings, annual earnings, institutional holders). Selecting a ticker anywhere (market averages,
  current picks) flows through `handlePick` in `App.tsx`, which sets `ticker` and triggers a chart
  fetch; `tableTrigger` is bumped to force the ticker-scoped child components to refetch.
- **Each data component fetches independently.** `DataTable`, `CompanyInfo`, `CurrentPicks`, and
  `PicksHistory` each own their own `useEffect`/`AbortController` fetch logic against
  `cloud_storage_url + endpoint`, rather than going through a shared data-fetching hook or `api.ts`.
  When adding a new data panel, follow this same self-contained pattern (own loading/error state,
  `AbortController` cleanup keyed on `[baseUrl, ticker, endpoint, trigger]`).
- **Shared UI primitives live in `src/components/ui/`:** `Card` (titled panel wrapper), `Toggle`
  (pill-style active/inactive button, `variant="primary" | "accent"`), and `StatusMessage`
  (`LoadingSpinner`/`ErrorMessage`/`EmptyMessage`). Use these instead of ad hoc className strings for
  any new panel, toggle button, or loading/error/empty state so styling stays consistent.
- **Chart image loading** uses an `<img>` tag pointed at `chart_service_url` with query params
  (`ticker`, `period`, `interval`, `eps`, cache-busting `_`) rather than a `fetch`, to avoid CORS —
  loading/error state is driven off the `<img>`'s `onLoad`/`onError`. `ImageViewer` is a pan/zoom
  modal opened by clicking the chart image.
- **Styling** is Tailwind CSS v4 via `@tailwindcss/vite` (no `tailwind.config.js`; see
  `vite.config.ts` and `src/index.css`'s `@import "tailwindcss"`).

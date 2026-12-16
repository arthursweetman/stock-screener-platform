## Stonks Web App

A clean React + Vite + TypeScript frontend to communicate with your backend API and Google Cloud Storage via signed URLs.

### Quick start

1. Install dependencies:

```bash
npm install
```

2. Configure environment:

- Create a `.env.local` file in the project root with:

```bash
VITE_API_BASE_URL=http://localhost:3000
```

If omitted, requests are made relative to the current origin.

3. Start the dev server:

```bash
npm run dev
```

Open the app, then use:

- API Explorer: Send GET/POST/PUT/PATCH/DELETE to your backend and inspect responses.
- Storage Manager: Upload files with signed URLs and list objects.

### Backend expectations

This UI assumes you expose endpoints like the following (you can adapt names in `src/lib/api.ts`):

- `POST /storage/signed-url`: returns a signed URL payload
  - Request body: `{ fileName, contentType, bucket?, folder? }`
  - Response: `{ url: string, method?: 'PUT'|'POST', headers?: Record<string,string>, objectName?: string }`

- `GET /storage/list?bucket=...&prefix=...`: returns an array of objects
  - Response: `[{ name, size?, updated?, mediaLink? }]`

If your routes differ, update the functions in `src/lib/api.ts`:

- `createUploadSignedUrl()`
- `listObjects()`

### Auth

If your API requires auth, place a token in `localStorage` under `authToken`. The `ApiClient` automatically adds a `Bearer` header when present.

### Tech

- Vite + React + TypeScript
- Tailwind CSS v4 via `@tailwindcss/vite`
- React Router

### Styling

Tailwind is enabled via `@tailwindcss/vite`. Global styles import Tailwind in `src/index.css`:

```css
@import "tailwindcss";
```

### Deployment

Build:

```bash
npm run build
```

Preview locally:

```bash
npm run preview
```

Serve the `dist/` directory with your static host. Set `VITE_API_BASE_URL` at build-time for different environments.

# React + TypeScript + Vite

This template provides a minimal setup to get React working in Vite with HMR and some ESLint rules.

Currently, two official plugins are available:

- [@vitejs/plugin-react](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react) uses [Babel](https://babeljs.io/) (or [oxc](https://oxc.rs) when used in [rolldown-vite](https://vite.dev/guide/rolldown)) for Fast Refresh
- [@vitejs/plugin-react-swc](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react-swc) uses [SWC](https://swc.rs/) for Fast Refresh

## React Compiler

The React Compiler is not enabled on this template because of its impact on dev & build performances. To add it, see [this documentation](https://react.dev/learn/react-compiler/installation).

## Expanding the ESLint configuration

If you are developing a production application, we recommend updating the configuration to enable type-aware lint rules:

```js
export default defineConfig([
  globalIgnores(['dist']),
  {
    files: ['**/*.{ts,tsx}'],
    extends: [
      // Other configs...

      // Remove tseslint.configs.recommended and replace with this
      tseslint.configs.recommendedTypeChecked,
      // Alternatively, use this for stricter rules
      tseslint.configs.strictTypeChecked,
      // Optionally, add this for stylistic rules
      tseslint.configs.stylisticTypeChecked,

      // Other configs...
    ],
    languageOptions: {
      parserOptions: {
        project: ['./tsconfig.node.json', './tsconfig.app.json'],
        tsconfigRootDir: import.meta.dirname,
      },
      // other options...
    },
  },
])
```

You can also install [eslint-plugin-react-x](https://github.com/Rel1cx/eslint-react/tree/main/packages/plugins/eslint-plugin-react-x) and [eslint-plugin-react-dom](https://github.com/Rel1cx/eslint-react/tree/main/packages/plugins/eslint-plugin-react-dom) for React-specific lint rules:

```js
// eslint.config.js
import reactX from 'eslint-plugin-react-x'
import reactDom from 'eslint-plugin-react-dom'

export default defineConfig([
  globalIgnores(['dist']),
  {
    files: ['**/*.{ts,tsx}'],
    extends: [
      // Other configs...
      // Enable lint rules for React
      reactX.configs['recommended-typescript'],
      // Enable lint rules for React DOM
      reactDom.configs.recommended,
    ],
    languageOptions: {
      parserOptions: {
        project: ['./tsconfig.node.json', './tsconfig.app.json'],
        tsconfigRootDir: import.meta.dirname,
      },
      // other options...
    },
  },
])
```

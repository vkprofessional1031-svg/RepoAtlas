# RepoAtlas — Web UI

Map, understand, and change any codebase.

This is the approved RepoAtlas UI, exported from the Figma Make prototype and set up as a standalone Vite + React + Tailwind v4 project.

## Run it

```bash
npm install
npm run dev
```

Then open the URL Vite prints (usually http://localhost:5173).

## Build

```bash
npm run build
npm run preview
```

## Notes

- All data is mock data (sample repo `acme/shopflow`). AI, indexing, and GitHub actions are simulated.
- The whole UI currently lives in `src/App.tsx`. Split it into components without changing any Tailwind classes to keep the design identical.

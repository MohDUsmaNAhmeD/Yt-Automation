# Next.js Migration Plan (Phase 3)

This document outlines the Vite/React editor migration into the Next.js app at the repo root.

## Current State (End of Phase 1)

- **Next.js app**: Scaffolded at `/` (root) with marketing pages at `/app/page.tsx`
- **Vite editor**: Still at `/frontend` (untouched, working)
- **Design system**: Locked in `tailwind.config.ts` with Makie green (#16A34A) and white theme
- **API rewrite**: `next.config.js` rewrites `/api` calls to `WORKER_URL` (Railway Python worker)

## Phase 3 Approach: Verbatim Migration

The editor will be migrated **without internal refactoring**. Follow this sequence:

### 1. Create `/app/editor` Route

```
app/
  page.tsx           # Marketing home page
  editor/
    page.tsx         # Editor entry point (fully client-rendered)
    layout.tsx       # Client layout with dark theme scope
```

### 2. Mount Editor as Single `'use client'` Boundary

Copy `frontend/src` verbatim into `app/editor/components/` and `app/editor/lib/`:

```
app/editor/
  page.tsx           # Mounts <EditorApp />
  layout.tsx         # Wraps in 'use client' + dark theme CSS module
  components/        # Copy of frontend/src/components/ (unchanged)
  lib/               # Copy of frontend/src/api.ts, types.ts, etc.
```

**Do NOT:**
- Convert editor components to Server Components
- Refactor state management or hooks
- Split the `'use client'` boundary

### 3. Resolve Vite → Next.js Compatibility

#### Import Paths
- Replace `import.meta.env.VITE_*` → use Next.js `process.env` or `NEXT_PUBLIC_*`
- Asset imports: `import image from './assets/file.svg'` → copy to `/public`, import normally

#### Aliases
- Vite uses `@` → `src/` (in `vite.config.ts`)
- Next.js uses `@` → `.` (project root, in `tsconfig.json`)
- Adjust imports manually or update `tsconfig.paths` to match

#### Styling
- Editor's dark theme CSS variables must be scoped to the editor `<div>` or wrapped component
- Use CSS Modules or scope with data attributes to prevent leaking into white marketing theme

#### API Calls
- Editor makes calls to `/api/...` endpoints
- `next.config.js` rewrites these to `WORKER_URL` automatically
- No code changes needed in the editor itself

### 4. Verification Checklist

Before Phase 4:
- [ ] Drag/resize timeline works in the editor route
- [ ] Timeline interaction responds to clicks
- [ ] Playhead scrubbing works
- [ ] Project state persists across navigation away and back
- [ ] Dark theme is scoped (doesn't leak into `/` page)
- [ ] `/api` calls resolve correctly to Python worker
- [ ] No console errors or missing imports

### 5. Delete `frontend/` Directory

Only after all above are verified:
```bash
rm -rf frontend/
```

## Why This Approach?

1. **Minimal risk**: Editor keeps its internal architecture unchanged
2. **Faster rollout**: No simultaneous refactoring of framework + component design
3. **Clean boundaries**: Single `'use client'` boundary prevents micro-services complexity
4. **Testable**: Can verify editor functionality before Phase 4 timeline UI wiring

## Phase 4 (Not This Session)

Once the editor is verified in `/app/editor`:
- Wire the timeline builder commands into the editor's action layer
- Add real project state serialization
- Integrate Supabase Auth (user sessions)
- Build job creation and status polling UI
- Add deployment and output sharing features

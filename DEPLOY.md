# Deploying TAE

Nothing in this file was deployed or tested live — there's no way to spin up
external hosting from the sandbox that built this project. What follows is
a concrete, specific path, not generic advice, but treat it as a starting
point to verify yourself, not a guarantee.

## Recommended: Fly.io (backend) + Vercel or Fly.io (frontend)

Fly.io works well here because the backend needs a normal always-on
process (not just serverless functions) for the in-memory session store
and AI response cache to behave sensibly during a demo.

### Backend on Fly.io

```bash
brew install flyctl   # or see fly.io/docs/getting-started
fly auth login
fly launch --dockerfile Dockerfile.backend --name tae-backend --no-deploy
fly secrets set ANTHROPIC_API_KEY=sk-...
fly deploy
```

`fly launch` will generate a `fly.toml` — make sure `internal_port = 8123`
matches the Dockerfile's `EXPOSE 8123`, and set the health check path to
`/health`.

### Frontend on Vercel

Simplest path since it's a static Vite build:

```bash
cd frontend
npm install -g vercel
vercel --build-env VITE_API_BASE_URL=https://tae-backend.fly.dev
```

Or on Fly.io alongside the backend using `Dockerfile.frontend` the same way.

### Redis

For a demo, the backend's `InMemoryCache` (see
`backend/ai_engineer/cache.py`) works fine without Redis at all — it's a
single process, so in-memory is genuinely sufficient until you need
multi-instance/persistence. Add Fly.io's managed Redis (`fly redis create`)
only when you actually need that; wiring it in is a one-file change in
`cache.py` by design.

## Before you demo

1. Confirm `curl https://your-backend-url/health` returns `{"status":"ok"}`.
2. Set `VITE_API_BASE_URL` to your real backend URL at frontend build time
   (Vite env vars are compile-time — you can't change this after the
   static build without rebuilding).
3. Set `ANTHROPIC_API_KEY` on the backend if you want the AI Engineer
   chat panel to work — without it, `/ask` returns a clean 503 rather
   than crashing, which is safe for a demo but obviously not the point.
4. CORS: `backend/api/main.py` currently allows `allow_origins=["*"]` —
   fine for a demo, tighten to your actual frontend origin before this
   is anything more than a demo.

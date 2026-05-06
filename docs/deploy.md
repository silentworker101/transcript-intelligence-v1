# Deploying to Vercel

## One-time setup

1. **Pre-compute the data locally** (Vercel cannot run the heavy pipeline inside a serverless function):

   ```bash
   pip install -r pipeline/requirements.txt
   PIPELINE_USE_LLM=1 OPENAI_API_KEY=sk-... \
     python -m pipeline.run --dataset dataset --out web/public/data
   ```

   Commit the resulting `web/public/data/*.json` so the dashboard ships with results baked in.

2. **Link the project**:

   ```bash
   cd web
   npx vercel link
   ```

3. **Add the OpenAI key** (used only by `app/api/chat/route.ts`):

   ```bash
   npx vercel env add OPENAI_API_KEY production
   npx vercel env add OPENAI_MODEL production   # optional, defaults to gpt-4o-mini
   ```

4. **Deploy**:

   ```bash
   npx vercel --prod
   ```

5. **Verify** with the smoke-test:

   ```bash
   bash ../scripts/verify-deploy.sh https://your-deployment.vercel.app
   ```

## Why the split

- The dashboard is fully static-rendered Next.js 14 reading `public/data/*.json` at build time. It works on Vercel's free tier and avoids serverless cold-start tax.
- The only dynamic surface is `/api/chat`, which calls OpenAI with a single transcript in context. We pin `maxDuration: 60` in `vercel.json` for the streamed response.
- Sentence-transformers + clustering are explicitly **not** in the runtime path. They only run during `pipeline/run.py` in your local terminal or in CI.

## Re-deploying after pipeline changes

Re-run `python -m pipeline.run`, commit `web/public/data/`, push. Vercel auto-redeploys; the static pages re-render with the new numbers.

## CI option (GitHub Actions)

If you want to re-run the pipeline on a schedule or on dataset changes, here is the minimal workflow that does it and pushes the result back:

```yaml
name: Refresh insights
on:
  workflow_dispatch:
  schedule: [{ cron: "0 6 * * 1" }]   # weekly, Monday 06:00 UTC
jobs:
  refresh:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.11" }
      - run: pip install -r pipeline/requirements.txt
      - run: python -m pipeline.run --dataset dataset --out web/public/data
        env:
          OPENAI_API_KEY: ${{ secrets.OPENAI_API_KEY }}
          PIPELINE_USE_LLM: "1"
      - uses: stefanzweifel/git-auto-commit-action@v5
        with:
          commit_message: "ci: refresh insights"
          file_pattern: web/public/data/*.json
```

Vercel picks up the commit and redeploys automatically.

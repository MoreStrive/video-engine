# Video engine backend

Python engine that moves each episode through the pipeline: idea → script → voice → scenes → render → shorts → packaging → final review. Workers call Claude (Anthropic API), the Remotion studio in `../studio`, and read-only YouTube/Reddit data.

## Setup

1. Python 3.12: `py -3.12 -m venv .venv` then `.venv/Scripts/python -m pip install -e ".[dev]"`.
2. Studio: `cd ../studio && npm install` (rendering needs Node.js on PATH).
3. Keys: copy `../.env.example` to `../.env` and fill it in. `.env` is git-ignored. The engine never prints or logs keys.
   - `ANTHROPIC_API_KEY`: create one at console.anthropic.com → Settings → API keys.
   - `YOUTUBE_API_KEY`: Google Cloud Console → create a project → APIs & Services → Library → enable "YouTube Data API v3" → Credentials → Create credentials → API key. Restrict it to the YouTube Data API v3. The free quota (10,000 units a day) covers several `engine ideas` runs.

## Commands

Run from `backend/` with `.venv/Scripts/python -m engine.cli <command>`:

| Command | What it does | Costs money |
|---|---|---|
| `validate` | Loads every profile and pack | no |
| `dry-run --channel example-channel` | Whole pipeline with canned Claude answers and fake renders, a few seconds | no |
| `dry-run --channel example-channel --render` | Same, but renders real video (about 2.5 minutes long plus 3 Shorts; takes several minutes) | no |
| `smoke claude` | One tiny Haiku call; prints tokens and USD | under $0.001 |
| `ideas example-channel --dry` | Collects YouTube outliers, Reddit top posts and search results, asks Claude for ideas, prints them | a few cents |
| `ideas example-channel` | Same, and creates the ideas as episodes waiting at the topic gate | a few cents |
| `run-episode --channel example-channel --title "..." --format explainer-test` | Real Claude episode, approving topic and script gates automatically, stopping at the final review | roughly $1–3 for explainer-test |
| `costs <episode id>` | Tokens and USD per worker | no |

Storage defaults to `../storage` (`ENGINE_STORAGE_DIR` or `--storage` override it); `dry-run` always uses `../storage/dry-run/` unless `--storage` is given. Every artifact is a folder `storage/episodes/<channel>/<episode>/<kind>.v<n>/` with a `manifest.json`. When Claude's output still fails its checks after two repairs, the raw output is saved in `storage/episodes/<channel>/<episode>/failed/`.

## Configuration

- `engine/config/models.yaml`: model, effort and token estimate per Claude task. A profile overrides with `models: {script: claude-sonnet-5-5}`.
- `engine/config/pricing.yaml`: USD per 1M tokens; edit when prices change. Budgets stay in tokens (`budgets.claude_tokens_per_episode`).
- Prompts: `../packs/formats/<format>/prompts/*.md.j2` and `../packs/ideas/idea.md.j2` (Jinja2; a missing variable is an error).

## Adding a channel

1. Create `channels/<slug>/profile.yaml` (copy `channels/example-channel/`; `id` must match the folder name).
2. Run `validate`, then `dry-run --channel <slug>`.

No engine code changes are needed.

## Tests

`.venv/Scripts/python -m pytest -q` — no test touches the network.

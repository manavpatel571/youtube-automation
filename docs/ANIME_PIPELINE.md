# Daily AI Anime / Animation Pipeline

This pipeline sits **alongside** the existing 9 AM news Shorts and 6 PM music video workflows. Those jobs are unchanged.

It scans recent AI/animation trends, writes a 40–60 second 9:16 storyboard, generates character frames, renders 2D anime scenes (Vidu Q4) and vertical action clips (Kling AI), stitches them with ffmpeg, and **defaults to dry-run** so nothing is posted until you review the bundle.

## What a run does

1. **Trend & news scanner** — YouTube Data API when `YOUTUBE_API_KEY` is set, otherwise public YouTube RSS/channel feeds. Instagram Graph API hashtag scan when Meta credentials exist. Optional JSON/RSS `trend_feeds`. If every live source is missing or fails, configured seed topics are used.
2. **Topic & storyboard agent** — Picks a topic or battle matchup and writes title, description, hashtags, and a scene-by-scene 9:16 shot list totaling 40–60 seconds. `CHARACTER_MODE=original` (default) invents original/parody characters. `CHARACTER_MODE=fan` allows fan matchups.
3. **Character frames** — Midjourney Niji via your proxy/webhook (`MIDJOURNEY_API_URL`) or a local/manual directory (`MIDJOURNEY_FRAME_DIR`). **Midjourney has no official public API.** If neither is set, the pipeline falls back to fal.ai Flux (`FAL_KEY`), then the existing Gemini/Pollinations image path, then placeholder frames.
4. **Scene generation** — Vidu Q4 (`VIDU_MODEL`, default `viduq4-preview`) for 2D anime scenes with reference images. Kling AI (`KLING_MODEL`, default `kling-4.5-preview`) for 9:16 action clips. Missing keys simulate clips with ffmpeg so dry-run still produces a review video.
5. **Assembly** — ffmpeg concatenates clips, adds a soundtrack/voiceover hook, and writes subtitle hooks.
6. **Publish** — `DRY_RUN=true` (default) skips YouTube and Instagram. `DRY_RUN=false` uploads a YouTube Short with the existing `YOUTUBE_TOKEN` OAuth setup and an Instagram Reel via Graph API.

Review artifacts land in `output/anime/<timestamp>/`:

- `manifest.json`
- `trends.json`
- `storyboard.json`
- `prompts.txt`
- `provider_status.json`
- `frames/`, `clips/`
- `anime_short.mp4` (when ffmpeg succeeds)

## GitHub Actions

Workflow file: [`.github/workflows/daily_anime_video.yml`](../.github/workflows/daily_anime_video.yml)

- Daily schedule: `17 8 * * *` (8:17 AM UTC / 1:47 PM IST)
- Manual **Run workflow** (`workflow_dispatch`) with:
  - `dry_run` default **true**
  - optional `topic_override`

Scheduled runs stay in dry-run unless the repository variable `ANIME_DRY_RUN` is set to `false`.

The existing workflows `daily_9am_video.yml` and `daily_6pm_video.yml` are not modified.

### Trigger a dry-run

1. Open **Actions → Daily AI Anime Video Pipeline → Run workflow**.
2. Leave **dry_run** checked (`true`).
3. Optionally set `topic_override`.
4. After the job finishes, download the **anime-review-bundle** artifact.
5. Watch `anime_short.mp4`, read `storyboard.json` / `prompts.txt`, and confirm `manifest.json` has `"dry_run": true`.

Local dry-run:

```bash
pip install -e .
DRY_RUN=true python -m pipeline.anime
# or
python main.py anime --dry-run
```

### Enable live posting

Only after you have reviewed dry-run artifacts:

1. Confirm YouTube OAuth (`YOUTUBE_TOKEN`) and Instagram Graph credentials already used by this repo.
2. Add the generation secrets below (Vidu, Kling, and a character-frame provider).
3. Either:
   - Run **workflow_dispatch** with **dry_run unchecked**, or
   - Set repository variable `ANIME_DRY_RUN` to `false` for the daily schedule.

Live posting is refused if `DRY_RUN` is anything other than an explicit false value.

## Required GitHub Secrets

| Secret | Used for | Required for dry-run? |
| --- | --- | --- |
| `GEMINI_API_KEY` | Storyboard writing and optional Gemini character frames | No — template storyboard is used if missing |
| `YOUTUBE_API_KEY` | YouTube Data API trend search | No — public feeds / seeds are used |
| `YOUTUBE_TOKEN` | Existing YouTube OAuth upload token JSON | Only for live posting |
| `META_ACCESS_TOKEN` | Instagram Graph trend scan + Reel publish | Only for live Instagram posting / IG scan |
| `INSTAGRAM_ACCOUNT_ID` | Instagram Graph user id | Same as above |
| `VIDU_API_KEY` | Vidu Q4 scene generation | No — clips are simulated if missing |
| `KLING_API_KEY` | Kling modern API (`Authorization: Bearer`) | No — clips are simulated if missing |
| `KLING_ACCESS_KEY` | Kling legacy JWT access key | Only if `KLING_API_STYLE=legacy` |
| `KLING_SECRET_KEY` | Kling legacy JWT secret | Only if `KLING_API_STYLE=legacy` |
| `FAL_KEY` | fal.ai Flux fallback frames | No |
| `MIDJOURNEY_API_URL` | Your Midjourney Niji proxy/webhook URL | No |
| `MIDJOURNEY_API_KEY` | Optional bearer token for that proxy | No |
| `ELEVENLABS_API_KEY` | Optional voiceover | No — a quiet original bed is mixed in |
| `SERPER_API_KEY` | Unused by the anime pipeline; kept for existing jobs | No |

`YOUTUBE_TOKEN` is the same secret the 9 AM / 6 PM uploaders already use. See `SETUP_YOUTUBE.md`.

## GitHub Variables (optional)

| Variable | Default | Purpose |
| --- | --- | --- |
| `ANIME_DRY_RUN` | `true` | Scheduled runs stay dry-run unless this is `false` |
| `CHARACTER_MODE` | `original` | `original` (parody/original cast) or `fan` |
| `VIDU_MODEL` | `viduq4-preview` | Vidu model name |
| `VIDU_API_BASE` | `https://api.vidu.com` | Vidu API host |
| `KLING_MODEL` | `kling-4.5-preview` | Kling model name |
| `KLING_API_BASE` | `https://api-singapore.klingai.com` | Kling API host |
| `KLING_API_STYLE` | `modern` | `modern` or `legacy` |
| `MIDJOURNEY_FRAME_DIR` | unset | Local/manual Niji frames checked into the runner workspace or downloaded separately |
| `TREND_FEED_URLS` | unset | Comma-separated JSON or RSS/Atom feeds |
| `YOUTUBE_TREND_QUERIES` | YAML defaults | Comma-separated YouTube search queries |
| `INSTAGRAM_TREND_HASHTAGS` | YAML defaults | Comma-separated hashtags without `#` |
| `YOUTUBE_CHANNEL_IDS` | unset | Channel IDs for public RSS fallback |

## Midjourney Niji

Midjourney does **not** publish an official public API. This repo never scrapes Midjourney.

Supported options:

1. **Proxy / webhook** — set `MIDJOURNEY_API_URL` to an endpoint you control. The pipeline `POST`s JSON:

   ```json
   {"prompt": "... --niji 6 --ar 9:16", "aspect_ratio": "9:16", "style": "niji", "model": "niji"}
   ```

   The proxy may return raw image bytes, or JSON with `image_url` / `url` / `image_base64`.

2. **Manual frames** — generate Niji images yourself and set `MIDJOURNEY_FRAME_DIR` to a folder of `.png` / `.jpg` / `.webp` files.

3. **Automated fallback** — fal.ai Flux if `FAL_KEY` is set, otherwise the repo's Gemini image helper, otherwise labeled placeholder frames.

## Provider API notes

- **Vidu Q4**: `POST {VIDU_API_BASE}/ent/v2/reference2video` with `Authorization: Token …`, `aspect_ratio=9:16`, reference images as data URIs. Poll `GET /ent/v2/tasks/{id}/creations`.
- **Kling modern**: `POST {KLING_API_BASE}/text-to-video/{KLING_MODEL}` with `settings.aspect_ratio=9:16`. Poll `GET /tasks?task_ids=`.
- **Kling legacy**: JWT from access/secret keys against `/v1/videos/text2video`.

## Tests

```bash
pip install -e ".[dev]"
pytest -q
```

Tests mock external APIs and run the dry-run pipeline end-to-end, including workflow YAML checks.

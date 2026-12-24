# Daily AI Anime / Animation Pipeline

This pipeline sits **alongside** the existing 9 AM news Shorts and 6 PM music video workflows. Those jobs are unchanged.

It scans recent AI/animation trends, writes a 40–60 second 9:16 storyboard, generates character frames, renders 2D anime scenes (Vidu Q4) and vertical action clips (Kling AI), stitches them with ffmpeg, and **defaults to dry-run** so nothing is posted until you review the bundle.

## Account Split (Shinrai 571)

Keep generation and publishing on separate Google accounts. A fresh clone must follow this split; do not reuse one login for both jobs.

| Role | Account | Used for | Never used for |
| --- | --- | --- | --- |
| Video generation | `manavp571@gmail.com` | Google Flow / Veo Pro, Gemini, Kling, Vidu, Midjourney, fal.ai, ElevenLabs, and other generation credentials | YouTube or Instagram channel sign-in / upload |
| Channel sign-in and upload | `shinrai571@gmail.com` | YouTube channel `@shinrai571` and Instagram `shinrai571` sign-in and uploading only | Any video generation, including Google Flow / Veo, Kling, Vidu, or Midjourney |

Rules:

1. **All video generation** uses `manavp571@gmail.com`. Never generate with `shinrai571@gmail.com`.
2. **`shinrai571@gmail.com` is upload-only** for YouTube `@shinrai571` and Instagram `shinrai571`.
3. Store generation API keys from the `manavp571@gmail.com` plans/projects. Store `YOUTUBE_TOKEN`, `META_ACCESS_TOKEN`, and `INSTAGRAM_ACCOUNT_ID` from the `shinrai571@gmail.com` channel login.
4. The canonical values live in `settings/anime_pipeline.yaml` under `accounts`. The pipeline refuses to run if those identities are swapped or mixed.
5. `YOUTUBE_TOKEN` for this anime workflow must be authorized while signed in as `shinrai571@gmail.com` for `@shinrai571`. Do not mint that token from `manavp571@gmail.com`.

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

1. Confirm upload credentials belong to `shinrai571@gmail.com` for YouTube `@shinrai571` and Instagram `shinrai571` (`YOUTUBE_TOKEN`, `META_ACCESS_TOKEN`, `INSTAGRAM_ACCOUNT_ID`).
2. Add the generation secrets below from `manavp571@gmail.com` (Google Flow / Veo, Vidu, Kling, Midjourney, and related keys). Never put generation keys on the Shinrai upload account.
3. Either:
   - Run **workflow_dispatch** with **dry_run unchecked**, or
   - Set repository variable `ANIME_DRY_RUN` to `false` for the daily schedule.

Live posting is refused if `DRY_RUN` is anything other than an explicit false value.

## Required GitHub Secrets

| Secret | Account | Used for | Required for dry-run? |
| --- | --- | --- | --- |
| `GEMINI_API_KEY` | `manavp571@gmail.com` | Storyboard writing and optional Gemini character frames | No — template storyboard is used if missing |
| `YOUTUBE_API_KEY` | `manavp571@gmail.com` | YouTube Data API trend search | No — public feeds / seeds are used |
| `VIDU_API_KEY` | `manavp571@gmail.com` | Vidu Q4 scene generation | No — clips are simulated if missing |
| `KLING_API_KEY` | `manavp571@gmail.com` | Kling modern API (`Authorization: Bearer`) | No — clips are simulated if missing |
| `KLING_ACCESS_KEY` | `manavp571@gmail.com` | Kling legacy JWT access key | Only if `KLING_API_STYLE=legacy` |
| `KLING_SECRET_KEY` | `manavp571@gmail.com` | Kling legacy JWT secret | Only if `KLING_API_STYLE=legacy` |
| `FAL_KEY` | `manavp571@gmail.com` | fal.ai Flux fallback frames | No |
| `MIDJOURNEY_API_URL` | `manavp571@gmail.com` | Your Midjourney Niji proxy/webhook URL | No |
| `MIDJOURNEY_API_KEY` | `manavp571@gmail.com` | Optional bearer token for that proxy | No |
| `ELEVENLABS_API_KEY` | `manavp571@gmail.com` | Optional voiceover | No — a quiet original bed is mixed in |
| `YOUTUBE_TOKEN` | `shinrai571@gmail.com` | YouTube OAuth upload token for `@shinrai571` | Only for live posting |
| `META_ACCESS_TOKEN` | `shinrai571@gmail.com` | Instagram Graph trend scan + Reel publish for `shinrai571` | Only for live Instagram posting / IG scan |
| `INSTAGRAM_ACCOUNT_ID` | `shinrai571@gmail.com` | Instagram Graph user id for `shinrai571` | Same as above |
| `SERPER_API_KEY` | unused | Unused by the anime pipeline; kept for existing jobs | No |

See `SETUP_YOUTUBE.md` for minting `YOUTUBE_TOKEN`. For this anime pipeline, complete that OAuth flow while signed in as `shinrai571@gmail.com` on `@shinrai571`.

## GitHub Variables (optional)

| Variable | Default | Purpose |
| --- | --- | --- |
| `ANIME_DRY_RUN` | `true` | Scheduled runs stay dry-run unless this is `false` |
| `ANIME_GENERATION_ACCOUNT` | `manavp571@gmail.com` | Must stay the generation account; pipeline rejects any other value |
| `ANIME_UPLOAD_ACCOUNT` | `shinrai571@gmail.com` | Must stay the upload account; pipeline rejects any other value |
| `ANIME_YOUTUBE_HANDLE` | `@shinrai571` | Destination YouTube channel |
| `ANIME_INSTAGRAM_HANDLE` | `shinrai571` | Destination Instagram account |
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

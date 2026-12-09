# CineStorm

A Python pipeline that takes one paragraph of story and produces a vertical reel by running eleven specialised agents in a fixed dependency order, rendering the clips on a free Kaggle GPU, and joining them with FFmpeg.

I built it because "AI video" demos are usually one prompt and one clip, and the interesting failure is never the single frame — it is the fourth shot, where the face has changed, the room has changed, and the lighting has drifted. So the agents here exist to lock decisions early and pass them forward verbatim: a style lock, a character bible, a set bible, a camera plan per scene, and a prompt that repeats the first three. The pipeline is the argument. The reel is the test.

## The eleven agents

Each is a class in `agents/`, loaded by `core/pipeline.py` in this order.

| # | Agent | File | What it leaves in `project.json` |
|---|---|---|---|
| 1 | Director | `agents/director.py` | `style_lock`, camera philosophy, lighting grammar, 6–12 negative constraints |
| 2 | Story Breakdown | `agents/story_breakdown.py` | `scenes[]`, each one action, clamped to 5–9 s |
| 3 | Character Bible | `agents/character_bible.py` | per-character 7-layer spec + verbatim `prompt_block` |
| 4 | Environment Bible | `agents/environment_bible.py` | per-location Kelvin lighting, palette, materials, `prompt_block` |
| 5 | Reference Images | `agents/reference_image.py` | `references/<id>_{front,side,hero}.png`, `storyboards/scene_NN_frame.png` |
| 6 | Cinematography | `agents/cinematography.py` | per-scene lens, shot size, movement, `motion_score` |
| 7 | Prompt Builder | `agents/prompt_builder.py` | one canonical prompt per scene, saved to `scene_prompts/` |
| 8 | Video Generator | `agents/video_generator.py` | `clips/scene_NN.mp4` |
| 9 | QC | `agents/qc.py` | `qc_score`, `qc_passed`, `qc_issues` per scene; retries failures |
| 10 | Audio | `agents/audio.py` | timed voiceover plan, `audio/voiceover.mp3` |
| 11 | Master Editor | `agents/editor.py` | `output/final_reel.mp4`, `timeline.json`, `subtitles.ass` |

Stage 5 is skippable (`--skip-references`). Stage 10 is skippable (`--skip-audio`) and is off by default when you construct `Pipeline` directly; the CLI turns it on.

## The flow

1. **Director** reads the story and writes a five-part `style_lock` sentence. Everything downstream quotes it verbatim. Bad output is repaired with hard-coded defaults rather than retried.
2. **Story Breakdown** slices the narrative into scenes, one visual action each, 5–9 s, using the SVALE beat (subject, verb, atmosphere, location, emotion). A corrupted response falls back to evenly-spaced placeholder beats.
3. **Character Bible** expands every character ID referenced by those scenes into a locked description plus a reusable prompt block.
4. **Environment Bible** does the same for locations: time of day, Kelvin lighting, palette, permanent set elements.
5. **Reference Images** renders three-view character sheets, location plates, and a keyframe per scene. This is the only stage that produces stills before video.
6. **Cinematography** maps emotion to a small closed set of camera moves (`static hold`, `slow push-in`, `slow pull-back`, `slow pan`, `gentle orbit`, `handheld gentle`) with numeric vectors and a motion score.
7. **Prompt Builder** assembles the per-scene prompt: action first, then dialogue and sound cues, character anchor, setting, lighting, lens, style lock. Prompts under 15 or over 110 words are replaced by a deterministic builder.
8. **Video Generator** pushes every scene to Kaggle in one kernel: SDXL-Lightning plate → Wan 2.1 VACE image-to-video (fallback Wan T2V, then LTX-Video) → optical-flow interpolation to 30 fps → Lanczos 1080p.
9. **QC** scores each clip 0–100 against the bibles, and on a score under 70 appends the reported issues to the prompt's negative clause and regenerates. After 3 attempts it accepts the clip and moves on.
10. **Audio** writes a timed voiceover script and renders it. **Editor** concatenates the clips, burns uppercase four-word subtitle cards, mixes narration over a synthesised bed, and normalises to −14 LUFS.

```
Director -> Story -> Character + Environment -> References
        -> Cinematography -> Prompts -> Video -> QC --(fail)--> Video (retry)
        -> Audio -> Editor -> output/final_reel.mp4
```

## Install

Python 3.10+, `ffmpeg` and `ffprobe` on PATH.

```bash
git clone https://github.com/HeyMeMukul/AI-Video-Pipeline.git
cd AI-Video-Pipeline
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# not in requirements.txt, but needed for the paths below
pip install fastapi uvicorn          # scripts/agy.py serve
pip install kaggle                   # the default video backend shells out to it
pip install edge-tts                 # the free voiceover path
pip install pytest                   # tests
```

The Gemini client prefers the newer `google-genai` SDK and falls back to the legacy `google-generativeai` package that `requirements.txt` installs. If you want the newer path: `pip install google-genai`.

## Environment

Copy `.env.example` to `.env`. In practice nothing runs without at least one LLM key; the router walks whichever providers it finds and falls back to HuggingFace last.

| Key | Needed for | Notes |
|---|---|---|
| `GOOGLE_API_KEY` | LLM, reference images | Simplest path. Free tier; also drives `gemini-2.5-flash-image` |
| `OPENROUTER_API_KEY` | LLM | Free `:free` model variants are hard-coded per tier |
| `OMNIROUTE_API_KEY` | LLM | Optional aggregator, highest priority if set |
| `DEEPSEEK_API_KEY`, `QWEN_API_KEY`, `NVIDIA_API_KEY`, `OPENAI_API_KEY` | LLM | Any one works as an alternative |
| `ANTHROPIC_API_KEY` | LLM | Ignored unless `ALLOW_EXPENSIVE_CLAUDE=1` |
| `HF_TOKEN` | LLM fallback, video | Rate limits only |
| `KAGGLE_USERNAME` + `KAGGLE_KEY` | Video (default) | Client writes `~/.kaggle/access_token` and `kaggle.json` for you |
| `KLING_ACCESS_KEY_1/2`, `KLING_SECRET_KEY_1/2`, `KLING_API_KEY_1/2` | Video (fallback) | Two accounts, rotated when credits run out |
| `KREA_API_KEY`, `FAL_KEY`, `REPLICATE_API_TOKEN` | Video (fallback) | Paid |
| `ELEVENLABS_API_KEY` | Voice | Optional; falls back to Edge-TTS |

## Cost, honestly

| Stage | Default | Money |
|---|---|---|
| LLM scripting | Gemini free tier, or OpenRouter free models | Quota-limited, not paid |
| Reference stills | `gemini-2.5-flash-image`, else Pollinations (no key, unauthenticated) | Free |
| Video | Kaggle Tesla T4, 16 GB | Free, 30 GPU-hours/week, one kernel per run |
| Voice | Edge-TTS | Free, no key |
| Assembly | local FFmpeg | Free |

The paid providers in `config.yaml` (`veo`, `fal`, `replicate`, `krea`, ElevenLabs) only fire if you set their keys *and* change `video.provider`. Out of the box this is a free-tier pipeline and the constraint is quota, not spend.

## Run it

```bash
python3 scripts/agy.py init --name aura_noir \
  --story-file story.txt --duration 20 --platform instagram_reel
python3 scripts/agy.py run --project projects/aura_noir/project.json

python3 scripts/agy.py status  --project projects/aura_noir/project.json
python3 scripts/agy.py stage   --project projects/aura_noir/project.json --stage qc
python3 scripts/agy.py reset   --project projects/aura_noir/project.json --stage video
python3 scripts/agy.py providers
```

Stages: `director · story · character · environment · references · cinematography · prompts · video · qc · audio · editor`. Platforms: `instagram_reel`, `youtube_shorts`, `tiktok` (9:16), `cinematic` (16:9). Re-running `run` skips any stage already marked complete in `project.json`.

Studio UI — the built bundle is committed under `web/static`, so the backend is enough:

```bash
python3 scripts/agy.py serve --port 8000     # http://localhost:8000
cd studio-ui && npm install && npm run dev   # http://localhost:5173, dev only
```

The UI exposes pitch, floor telemetry over `/ws`, per-stage dispatch (`/api/project/{name}/run-stage`), full runs, project listing, and media streaming. `studio-ui/` is React + Vite + Zustand; rebuild with `npm run build` if you change it.

## What a project looks like

```
projects/<name>/
├── project.json            every agent's output, one file
├── story.txt
├── references/             character sheets, location plates
├── storyboards/            scene_NN_frame.png, the I2V first frame
├── scene_prompts/          scene_NN_prompt.txt, exactly what was sent
├── clips/                  scene_NN.mp4
├── audio/                  audio_plan.json, voiceover_script.txt, voiceover.mp3
└── output/                 final_reel.mp4, timeline.json, <name>.timeline, subtitles.ass
```

`timeline.json` is also written in a portable `.timeline` shape for non-destructive editing. `*.mp4`, `*.wav` and `*.mp3` are gitignored, so the checked-in example projects ship metadata and stills only.

## Tests

```bash
python -m pytest tests/test_pipeline.py -v
```

Twelve tests. They mock the LLM, mock `VideoClient.generate`, and force the Kaggle client to report itself unconfigured, so the suite is hermetic — no keys, no GPU, no network. They prove the stage order and the schema round-trip, not the output quality.

## Where it breaks

- **QC never sees a frame.** It checks that a non-empty clip file exists and asks the text model to grade the prompt against the bibles. A 93/100 means the paperwork agrees with itself. Faces, hands and physics are unaudited.
- **Clips are about five seconds.** For any scene over 4 s, Wan renders 81 frames at 16 fps and interpolates to 30; `timeline.json` records the requested 6–8 s, so the timeline and the actual reel can disagree.
- **Nothing is generated with sound.** Wan 1.3B is silent. Dialogue in the prompt is text. With the audio stage on you get one continuous TTS read plus a 48 Hz sine and pink-noise bed in the editor — there is no score generation, despite `audio.music_provider: suno` in config.
- **The voiceover is not line-synced.** The audio agent concatenates all lines and renders one file, placed at 0.5 s. Timings in `audio_plan.json` describe intent, not the waveform.
- **Render time is dominated by setup.** One kernel push installs diffusers, downloads SDXL-Lightning and Wan weights, then renders sequentially, with a 60-minute ceiling. A retry costs another full round trip.
- **`agy create` is broken.** It ends with `Pipeline(state.project_file)`, and `ProjectState` has no such attribute. Use `init` then `run`.
- **FFmpeg failure is not fatal.** On error or timeout (600 s) the editor writes `filelist.txt`, sets `final_reel_path` to it, and still marks the stage complete.
- **`skills/` is not read at runtime.** `load_prompt_file` only opens `prompts/<agent>.md`. The long-form `skills/*/SKILL.md` documents are reference material for whoever is editing the prompts.
- **Committed projects contain absolute paths** (`/home/cyb3rfy/AI-Video/...`). They are examples, not portable fixtures.

## Layout

```
agents/        eleven agents, one file each
core/          pipeline · project state · llm router · video/image/kaggle clients
prompts/       system prompt per agent, loaded at runtime
skills/        long-form craft notes per agent, documentation only
scripts/agy.py CLI
web/           FastAPI backend + committed static UI build
studio-ui/     React source for that build
tests/         hermetic pipeline tests
projects/      example productions
```

MIT — see `LICENSE`.

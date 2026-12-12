<p align="center">
  <img src="assets/banner.png" alt="CineStorm — eleven agent stages from a paragraph to a cut film" width="100%">
</p>

<h1 align="center">CineStorm</h1>

<p align="center">
  <b>Eleven agents, one locked look, a finished vertical film.</b><br>
  A paragraph goes in. Character and set bibles, keyframe plates, Wan 2.1 clips and an
  FFmpeg master come out.
</p>

<p align="center">
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-A78BFA.svg"></a>
  <a href="requirements.txt"><img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-3776AB.svg"></a>
  <a href="https://github.com/HeyMeMukul/AI-Video-Pipeline/stargazers"><img alt="GitHub stars" src="https://img.shields.io/github/stars/HeyMeMukul/AI-Video-Pipeline?color=A78BFA"></a>
  <a href="https://github.com/HeyMeMukul/AI-Video-Pipeline/issues"><img alt="Issues" src="https://img.shields.io/github/issues/HeyMeMukul/AI-Video-Pipeline"></a>
</p>

<p align="center">
  <a href="#-what-it-does">What it does</a> ·
  <a href="#-quickstart">Quickstart</a> ·
  <a href="#-how-it-works">How it works</a> ·
  <a href="#-requirements">Requirements</a> ·
  <a href="#-limits-and-non-goals">Limits</a>
</p>

---

The failure that matters in generated video is never the first frame. It is the fourth shot,
where the face has changed, the room has changed and the light has drifted. Most tools solve
this by generating one more clip and hoping.

CineStorm is a film pipeline built the other way round. Each agent locks a decision early and
passes it forward **verbatim**: a style lock, a character bible, a set bible, a camera plan per
scene, a prompt that quotes the first three. The clips are rendered by Wan 2.1 on a free Kaggle
T4; the cut is local FFmpeg.

> **The fourth shot is the test.** Any model can open on a good frame. CineStorm writes the face,
> the room and the light into JSON before the first frame is rendered — and quotes that JSON in
> every prompt after it.

## ✨ What it does

One CLI, `scripts/agy.py`, runs eleven agents in dependency order. Each stage rewrites
`project.json`; the last column is what survives on disk.

| Stage | Tool | What it locks or produces | Artifact |
|---|---|---|---|
| `director` | LLM router | `style_lock`, lighting grammar, up to 12 avoid rules | `project.json` → `director_notes` |
| `story_breakdown` | LLM router | scenes with one action each, clamped to 5–9 s | `project.json` → `scenes[]` |
| `character_bible` | LLM router | 7-layer character spec and a fixed `prompt_block` | `project.json` → `characters{}` |
| `environment_bible` | LLM router | time of day, Kelvin lighting, palette, set elements, `prompt_block` | `project.json` → `locations{}` |
| `reference_image` | `gemini-2.5-flash-image`, then Pollinations | character sheets (front/side/hero), a location plate, one keyframe per scene | `references/<id>_*.png`, `storyboards/scene_NN_frame.png` |
| `cinematography` | LLM router | shot type, lens, movement, 6DoF camera vector, `motion_score` | `project.json` → `scenes[].camera` |
| `prompt_builder` | LLM router | one action-first prompt per scene, 15–110 words | `scene_prompts/scene_NN_prompt.txt` |
| `video_generator` | Wan 2.1 1.3B on a Kaggle T4 | one silent clip per scene (VACE I2V, T2V and LTX fallbacks) | `clips/scene_NN.mp4` |
| `qc` | LLM router | 0–100 score, issues, regeneration flag; pass mark 70, 3 tries | `project.json` → `scenes[].qc_*` |
| `audio` | LLM router + Edge-TTS | music direction, timed voiceover lines, foley cues | `audio/audio_plan.json`, `audio/voiceover_script.txt` |
| `editor` | local `ffmpeg` / `ffprobe` | concat, burned ASS subtitles, loudness normalisation | `output/final_reel.mp4`, `output/timeline.json`, `output/subtitles.ass` |

The eight LLM stages share `core/llm.py`'s router: Gemini free tier by default, with OpenRouter,
DeepSeek, Qwen, NVIDIA NIM, Anthropic, OpenAI and HuggingFace auto-detected from `.env`.

**What "locked" means.** The character agent writes a fixed `prompt_block` per person; the
environment agent writes one per location. Downstream prompts copy those strings instead of
re-describing a face or a room, so the same description reaches every scene. The camera plan and
the director's avoid list travel the same way.

**What a keyframe is.** `reference_image` produces a first-frame plate for every scene
(`storyboards/scene_NN_frame.png`). The Kaggle kernel uses that plate as the image-to-video
conditioning frame, so the scene starts on the composition the pipeline actually planned.

<p align="center">
  <a href="docs/frame-01.jpg"><img src="docs/frame-01.jpg" width="31%" alt="A black faceted perfume bottle with a rose-gold collar on a polished brass plinth, warm amber crystal shapes behind it"></a>
  <a href="docs/frame-02.jpg"><img src="docs/frame-02.jpg" width="31%" alt="A clear rectangular perfume bottle with a chrome cap in flat grey studio light, a dark liquid splash spreading across the floor"></a>
  <a href="docs/frame-03.jpg"><img src="docs/frame-03.jpg" width="31%" alt="A six-sided faceted flacon with a black diamond-cut cap and gold collar on a grey backdrop, mirrored in the surface below"></a>
</p>
<p align="center"><sub>Three keyframe plates from <a href="projects/aura_noir/project.json"><code>aura_noir</code></a> — 500×875, downscaled from 768×1344. Each was the opening frame of a 6–7 s scene.</sub></p>

The surfaces hold: bevels keep their specular edges, the reflection in the third plate meets the
plinth, the grey falls off like a studio sweep. Then look at the silhouettes. All three came from
one character id, `aura_noir_bottle`, and they are three different bottles. QC scored them 93, 93
and 92 — it never decodes a frame. That is the pipeline's clearest statement of what it has not
solved.

## ⚡ Quickstart

You need Python 3.10+, `ffmpeg` and `ffprobe` on `PATH`, a free Kaggle account with an API token
(the T4 path), and one LLM key. Google AI Studio's Gemini free tier is the default; OpenRouter,
DeepSeek, Qwen, NVIDIA NIM, Anthropic, OpenAI and HuggingFace are auto-detected from `.env`.

```bash
git clone https://github.com/HeyMeMukul/AI-Video-Pipeline.git
cd AI-Video-Pipeline
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# not in requirements.txt; the default video and TTS paths shell out to them
pip install kaggle edge-tts

cp .env.example .env
# set one LLM key, plus KAGGLE_USERNAME and KAGGLE_KEY
python3 scripts/agy.py providers      # shows which model each agent will use
```

```bash
printf 'A black glass perfume bottle turns in a dark studio.\n' > story.txt

python3 scripts/agy.py init --name aura_noir --story-file story.txt \
  --duration 20 --platform instagram_reel

python3 scripts/agy.py run --project projects/aura_noir/project.json
python3 scripts/agy.py status --project projects/aura_noir/project.json
```

`init` writes `project.json`, `story.txt` and five empty directories, then prints the `run`
command. It does not start the pipeline. `scene_prompts/` appears when the prompt builder first
runs.

Stages resume, so a failed Kaggle run does not cost you the bibles:

```bash
python3 scripts/agy.py stage --project projects/aura_noir/project.json --stage video
python3 scripts/agy.py reset --project projects/aura_noir/project.json --stage qc
```

The suite is hermetic — mocked LLM, mocked video client, Kaggle forced unconfigured:

```bash
pip install pytest
python -m pytest tests/test_pipeline.py -q     # 12 passed
```

The studio floor is a FastAPI app with a committed React build in `web/static`:

```bash
pip install fastapi uvicorn
python3 scripts/agy.py serve --port 8000
```

## 🧠 How it works

```mermaid
flowchart TD
  A[Story brief<br/>duration + platform] --> B[Director<br/>style lock + avoid rules]
  B --> C[Breakdown and bibles<br/>scenes, characters, locations]
  C --> D[Keyframes<br/>sheets, plates, first frame per scene]
  D --> E[Camera and prompt<br/>shot, motion, 15-110 words]
  E --> F[Wan 2.1 on free Kaggle T4<br/>one silent clip per scene]
  F --> G{Text-only QC<br/>score out of 100}
  G -->|under 70, up to 3 retries| F
  G -->|accepted| H[Audio plan + FFmpeg master<br/>concat, ASS subtitles, -14 LUFS]
```

The interface between agents is plain JSON, not a shared chat log. `project.json` holds the
director notes, both bibles, every scene's camera and prompt state, and eleven completion flags.
Run skips any stage already flagged true; `stage` forces one; `reset` clears a flag so the next
run redoes it. Most agents assert their prerequisites, so you cannot jump to `video` without a
prompt, or to `qc` without a clip.

**The render.** The Kaggle kernel tries Wan VACE 1.3B image-to-video, falls back to Wan T2V 1.3B,
then LTX-Video 2B. On the Wan path it generates 65 or 81 frames at 16 fps, uses optical-flow
interpolation to reach 30 fps, and Lanczos to reach 1080×1920. The T4 has 16 GB, so it runs one
kernel per project and polls for completion with a 60-minute ceiling.

**The cut.** The editor concatenates the clips, scales and pads to the platform frame, adds a
light unsharp and contrast/saturation pass, burns ASS subtitles when there is dialogue or
voiceover, and normalises to −14 LUFS with `loudnorm`. Output defaults to 1080×1920 at 30 fps,
`libx264`, CRF 18.

## 📦 Requirements

- Linux (tested), Python 3.10+, `ffmpeg` and `ffprobe`
- A Kaggle account and API token — `provider: kaggle` is the default and the T4 is free
- One LLM key. Gemini free tier works; the router also reads OpenRouter, DeepSeek, Qwen, NVIDIA
  NIM, Anthropic, OpenAI and HuggingFace keys
- `kaggle` and `edge-tts` are installed separately — they are not in `requirements.txt`
- Optional: `fastapi` + `uvicorn` for the studio UI; Node 18+ only if you rebuild `studio-ui/`

## 🧱 Layout

```text
agents/            eleven agents, one file each
core/              project state, pipeline, LLM router, image/video clients, Kaggle bridge
prompts/           editable per-agent prompts, read at runtime
skills/            per-agent design notes (never imported)
projects/          committed example records: project.json, references, storyboards
scripts/agy.py     CLI: init, run, stage, reset, status, list, serve, providers
web/ + studio-ui/  FastAPI backend and its React source; the build ships in web/static
docs/              the three keyframe plates above
references/        reverse-engineered tool profiles
```

Everything a run produces lands under `projects/<name>/`:

```text
project.json          every agent's state, plus 11 completion flags
references/           character sheets, location plates
storyboards/          scene_NN_frame.png — the I2V first frame
scene_prompts/        scene_NN_prompt.txt — exactly what was sent
clips/                scene_NN.mp4
audio/                audio_plan.json, voiceover_script.txt
output/               final_reel.mp4, timeline.json, subtitles.ass
```

## 💸 Cost

| Stage | Default backend | Bill |
|---|---|---|
| Scripting, bibles, prompts, QC | Gemini free tier; OpenRouter `:free` models if that key is set | quota, not spend |
| Stills and keyframes | `gemini-2.5-flash-image`, then Pollinations with no key | free |
| Clips | Kaggle Tesla T4, Wan 2.1 1.3B, one kernel per run | free, 60-minute wait ceiling |
| Voice | Edge-TTS | free |
| Assembly | local `ffmpeg` and `ffprobe` | free |

`krea`, `fal`, `replicate`, `veo` and ElevenLabs are wired but dormant: they fire only if you set
the key *and* change `video.provider` or `audio.tts_provider`. Out of the box the bottleneck is
quota and a 16 GB card, not a card on file.

## ⚠️ Limits and non-goals

- **Wan renders silent video.** The kernel's audio phase prints `Phase 3: skipped (no separate
  audio by design)` and does nothing else. No clip has a soundtrack to extract.
- **The audio stage produces a plan, not a mix.** It asks an LLM for music direction, timed
  voiceover lines and foley cues. A `voiceover.mp3` appears only if ElevenLabs or `edge-tts`
  renders one; otherwise the master is silent.
- **No media is checked in.** `*.mp4`, `*.wav` and `*.mp3` are gitignored, so no committed
  project carries a clip, a voiceover or a reel. The example projects are records, not fixtures.
- **QC never sees a frame.** `_check_clip_file` stats the path, then a text model grades the
  prompt against the bibles. A 93 is paperwork agreeing with itself.
- **81 frames at 16 fps is 5.06 s.** A 7 s beat is written as 7 s in `timeline.json` while the
  clip is 5 s, so the timeline and the reel disagree.
- **The last fallback is not an error.** `_mock_generate` builds a clip from the keyframe with
  `zoompan` and per-frame noise, so a dead API key still produces an `.mp4` that looks rendered
  until you watch it.
- **The fallback cascade is hard-coded.** `VideoClient.generate` tries `kling → krea →
  huggingface → veo → mock`; `video.fallback_order` in `config.yaml` is never read.
- **`skills/` is never read at runtime.** `load_prompt_file` opens `prompts/<agent>.md`. The
  `SKILL.md` files are notes for whoever edits those prompts.
- **`agy create` is broken.** It ends with `Pipeline(state.project_file)` and `ProjectState` has
  no `project_file`; use `init` then `run`.
- **Committed projects carry absolute paths** from the author's machine. They are records, not
  portable fixtures.
- **Non-goals.** No hosted service, no multi-tenant queue, no lip-sync, no 4K, no native
  generated audio. It is a 1.3B model on a free GPU, and it shows at the edges: hands, small
  faces and on-screen text are the first things to break.

## 🤝 Contributing

Issues and pull requests are welcome. The most useful contribution is a better prompt in
`prompts/` — the rubrics are plain Markdown and the pipeline reads them at runtime. If you hit a
drift case, attach the project folder's `project.json` and the prompt that produced it.

## 📄 License

[MIT](LICENSE) © 2026 HeyMeMukul. Use it, fork it, sell a service built on it — just keep the
copyright notice.

The code is MIT. The frames in `docs/` and the plates under `projects/` are example output, not
licensed stock footage.

---

<p align="center"><sub>
text to video · ai film pipeline · multi-agent · wan 2.1 · kaggle t4 · diffusion video ·
image to video · character consistency · storyboard · ffmpeg · python · gemini · self-hosted ·
vertical video · instagram reels · youtube shorts
</sub></p>

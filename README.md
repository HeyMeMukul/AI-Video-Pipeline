# AI-Video-Pipeline

> Eleven agent stages from a paragraph to a cut film: locked bibles, generated keyframes, Wan clips, an FFmpeg master. MIT licensed.

[![license](https://img.shields.io/badge/license-MIT-blue)](LICENSE) [![python](https://img.shields.io/badge/python-3.10%2B-blue)](requirements.txt) [![ffmpeg](https://img.shields.io/badge/cut-ffmpeg-blue)](output/)

The failure that matters in generated video is never the first frame. It is the fourth shot, where the face has changed, the room has changed and the light has drifted. Each agent here locks one decision early and passes it forward verbatim — a style lock, a character bible, a set bible, a camera plan per scene, a prompt that quotes the first three. Wan 2.1 renders the clips on a free Kaggle T4. The cut is local FFmpeg.

## Contents

- [Agents](#the-agents) · [End-to-end](#one-shot-end-to-end) · [On disk](#what-lands-on-disk) · [Cost](#cost) · [Quick start](#quick-start) · [Limits](#known-limits) — 60-second version: **`pip install -r requirements.txt`, `agy init`, `agy run`, `agy status`. Every stage resumes; artefacts land under `projects/<name>/`.**

<table>
  <tr>
    <td width="33%" valign="top"><a href="docs/frame-01.jpg"><img src="docs/frame-01.jpg" alt="A black faceted perfume bottle with a rose-gold collar standing on a polished brass plinth, warm amber crystal shapes and specular highlights behind it" width="100%"></a><br><sub><b>aura_noir</b> 01 · flacon on the plinth</sub></td>
    <td width="33%" valign="top"><a href="docs/frame-02.jpg"><img src="docs/frame-02.jpg" alt="A clear rectangular perfume bottle with a chrome cap in flat grey studio light, a dark liquid splash spreading across the floor around its base" width="100%"></a><br><sub><b>aura_noir</b> 02 · spill across the sweep</sub></td>
    <td width="33%" valign="top"><a href="docs/frame-03.jpg"><img src="docs/frame-03.jpg" alt="A six-sided faceted flacon with a black diamond-cut cap and gold collar on a plain grey backdrop, mirrored in the surface beneath it" width="100%"></a><br><sub><b>aura_noir</b> 03 · cap seated</sub></td>
  </tr>
</table>

These are the three keyframe plates for `aura_noir`, 768×1344 downscaled, each the opening frame of a 6–7 s scene. The clips they seeded are gitignored; the plates are not.

The surfaces are better than a free T4 has any right to produce. The bevels hold their specular edges, the reflection in 03 meets the plinth where it should, and the grey in 02 falls off like a real studio sweep. Four diffusion steps, nothing retouched.

Then look at the silhouettes. One character id, `aura_noir_bottle`, and three different bottles: the pipeline's own output is the clearest statement of what it has not solved. QC scored these scenes 93, 93 and 92 — it never decodes a frame.

## The agents

Each agent is one file in `agents/`, imported and run in this order by `core/pipeline.py`. All eleven rewrite `project.json`; the last column names the artefact that survives on disk. The character and environment agents exist so a downstream prompt can quote a locked string instead of re-describing a person or a room.

| Agent | Input | Output | File it writes |
|---|---|---|---|
| `director` | story, duration, platform | `style_lock`, lighting grammar, up to 12 avoid rules | `project.json` → `director_notes` |
| `story_breakdown` | story + director notes | scenes, one action each, clamped to 5–9 s | `project.json` → `scenes[]` |
| `character_bible` | character ids named by the scenes | body, height, face, clothing, personality, keywords, `prompt_block` | `project.json` → `characters{}` |
| `environment_bible` | location ids named by the scenes | time of day, Kelvin lighting, palette, set elements, `prompt_block` | `project.json` → `locations{}` |
| `reference_image` | both bibles, scenes | character sheets, location plate, one keyframe per scene | `references/<id>_*.png`, `storyboards/scene_NN_frame.png` |
| `cinematography` | scenes + emotion | shot type, lens, movement, 6DoF vector, `motion_score` | `project.json` → `scenes[].camera` |
| `prompt_builder` | everything above | one prompt per scene, 15–110 words, action first | `scene_prompts/scene_NN_prompt.txt` |
| `video_generator` | prompts + keyframes | one silent clip per scene | `clips/scene_NN.mp4` |
| `qc` | clip path, prompt, bibles | 0–100 score, issues, regeneration flag | `project.json` → `scenes[].qc_*` |
| `audio` | scenes, durations | music direction, timed voiceover lines, foley cues | `audio/audio_plan.json`, `audio/voiceover_script.txt` |
| `editor` | clips + audio plan | concat, burned subtitles, loudness normalisation | `output/final_reel.mp4`, `output/timeline.json`, `output/subtitles.ass` |

## One shot, end to end

`impl` writes the artefact shown. `live` is an LLM stage whose artefact is a plan, not media. `STUB` is a step the lifecycle needs and the code does not implement. `input` is what you supply.

```text
[01] brief          story.txt                                    input
  │
  ▼
[02] treatment      project.json: director_notes.style_lock      impl
  │
  ▼
[03] shot list      project.json: scenes[]                       impl
  │
  ▼
[04] ref stills     references/<id>_{front,side,hero}.png        impl
  │
  ▼
[05] keyframe       storyboards/scene_NN_frame.png               impl
  │
  ▼
[06] clip render    clips/scene_NN.mp4  65-81 frames @ 16fps     impl
  │
  ▼
[07] frame extract  nothing decodes the mp4 back to PNG          STUB
  │
  ▼
[08] audio plan     audio/audio_plan.json, voiceover_script.txt  live
  │
  ▼
[09] assembly       output/filelist.txt -> final_reel.mp4        impl
  │
  ▼
[10] master         timeline.json, subtitles.ass, -14 LUFS       impl
```

Two things the diagram flattens. QC sits after the render and loops back: a score under 70 appends the reported issues to the prompt's negative clause and regenerates, up to three attempts, then accepts the clip anyway. And the audio stage runs before assembly because the editor mixes its plan — the sound is built at the master step, not baked into the clips.

The weakest joint is 07. Nothing in this repo reads a frame back out of a rendered `.mp4`; the `clips/scene_NN_frame.png` files in `aura_noir` are the downloaded plates, byte-identical to `storyboards/`. So the three images at the top are Phase 1 output, not video stills, and there is no thumbnailer to point at.

## What lands on disk

```text
projects/<name>/
├── project.json          every agent's state, plus 11 completion flags
├── story.txt
├── references/           character sheets, location plate
├── storyboards/          scene_NN_frame.png — the I2V first frame
├── scene_prompts/        scene_NN_prompt.txt — exactly what was sent
├── clips/                scene_NN.mp4
├── audio/                audio_plan.json, voiceover_script.txt
└── output/               final_reel.mp4, timeline.json, subtitles.ass
```

Resumability is the flags. `run` skips any stage already true in `project.json`; `stage` runs one regardless; `reset` clears a flag so the next `run` redoes it. Most agents assert their prerequisites, so you cannot jump to `video` without a prompt, or to `qc` without a clip.

```bash
python3 scripts/agy.py run   --project projects/aura_noir/project.json
python3 scripts/agy.py stage --project projects/aura_noir/project.json --stage video
python3 scripts/agy.py reset --project projects/aura_noir/project.json --stage video
```

## Cost

| Stage | Default backend | Bill |
|---|---|---|
| Scripting, bibles, prompts, QC | Gemini free tier; OpenRouter `:free` models if that key is set | quota, not spend |
| Stills and keyframes | `gemini-2.5-flash-image`, then Pollinations with no key | free |
| Clips | Kaggle Tesla T4, Wan 2.1 1.3B, one kernel per run | free, 60-minute wait ceiling |
| Voice | Edge-TTS | free |
| Assembly | local `ffmpeg` and `ffprobe` | free |

`krea`, `fal`, `replicate`, `veo` and ElevenLabs are wired but dormant: they fire only if you set the key *and* change `video.provider` or `audio.tts_provider`. Out of the box the bottleneck is quota and a 16 GB card, not a card on file.

## Quick start

Python 3.10+, `ffmpeg` and `ffprobe` on `PATH`.

```bash
git clone https://github.com/HeyMeMukul/AI-Video-Pipeline.git
cd AI-Video-Pipeline
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# not in requirements.txt; the default paths shell out to them
pip install kaggle edge-tts
# then set one LLM key and KAGGLE_USERNAME / KAGGLE_KEY
cp .env.example .env

printf 'A black glass perfume bottle turns in a dark studio.\n' > story.txt
python3 scripts/agy.py init --name aura_noir --story-file story.txt \
  --duration 20 --platform instagram_reel
python3 scripts/agy.py run --project projects/aura_noir/project.json
python3 scripts/agy.py status --project projects/aura_noir/project.json
```

`agy init` only writes `project.json`, `story.txt` and five empty directories; it prints the `run` command instead of starting. `scene_prompts/` appears when the prompt builder first runs.

The suite is hermetic: mocked LLM, mocked `VideoClient.generate`, Kaggle forced unconfigured. Twelve tests, about a second, and they prove stage order and schema round-trip, not output quality.

```bash
python -m pytest tests/test_pipeline.py -q     # 12 passed
python3 scripts/agy.py serve --port 8000       # needs pip install fastapi uvicorn
```

`serve` mounts the committed build in `web/static`, so the backend alone is enough; `studio-ui/` is its React source.

## Known limits

- **Wan renders silent video.** Phase 3 of the Kaggle kernel prints `Phase 3: skipped (no separate audio by design)` and does nothing else. No clip has a soundtrack to extract.
- **`AudioAgent` is a live stage, so the artefacts have no baked audio.** It asks an LLM for a music direction, timed voiceover lines and foley cues, then writes `audio_plan.json` and `voiceover_script.txt`. A `voiceover.mp3` appears only if ElevenLabs or `edge-tts` renders one; `marvel_legacy_intro/audio/voiceover.txt` is the placeholder left when TTS is missing.
- **No media is checked in.** `*.mp4`, `*.wav` and `*.mp3` are gitignored, so no committed project carries a clip, a voiceover or a reel. The editor's bed is a 48 Hz sine, a pink-noise burst and a 65 Hz thump, mixed only when a voiceover file exists — otherwise the master is silent.
- **`skills/` is never read at runtime.** `load_prompt_file` opens `prompts/<agent_name>.md` and returns `""` when it is absent. Nothing in the Python imports `skills/`; the `SKILL.md` files are notes for whoever edits the prompts.
- **The fallback cascade is hard-coded, not the YAML list.** `VideoClient.generate` calls the configured provider, then on any exception tries `kling → krea → huggingface → veo → mock`, skipping whichever is already configured. `video.fallback_order` in `config.yaml` is never read; `fal` and `replicate` are reachable only by setting `video.provider`.
- **The last fallback is not an error path.** `_mock_generate` builds a clip from the keyframe with `zoompan` and per-frame noise, so a dead API key still produces an `.mp4` that looks rendered until you watch it.
- **QC never sees a frame.** `_check_clip_file` stats the path, then a text model grades the prompt against the bibles. A 93 is paperwork agreeing with itself.
- **81 frames at 16 fps is 5.06 s.** A 7 s beat is recorded as 7 s in `timeline.json` while the clip is 5 s, so the timeline and the reel disagree.
- **`agy create` is broken.** It ends with `Pipeline(state.project_file)` and `ProjectState` has no `project_file`; use `init` then `run`.
- **Committed projects carry absolute paths** (`/home/cyb3rfy/AI-Video/...`). They are records, not portable fixtures.

## License

MIT — see `LICENSE`.

Built by Mukul Joshi — cyb3rfy.me

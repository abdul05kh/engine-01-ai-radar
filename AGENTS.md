---
description: Core security, CI fallback, audio mastering, and motion-direction guardrails for Engine 01 AI Radar (Future Signal AI).
---

# Engine 01 AI Radar — Workspace Rules

## 1. Public-Repo Security & `.gitignore`
- Never use a blanket `*.json` ignore pattern (it breaks `package.json`, `package-lock.json`, and `tsconfig.json`).
- Explicitly ignore only credential, runtime, and model-weight patterns: `.env`, `.env.*`, `rclone.conf`, `client_secret*.json`, `token*.json`, `credentials*.json`, `*service_account*.json`, `work/`, `out/`, `node_modules/`, `public/master_audio.wav`, `public/timeline.json`, `*.onnx`, `*.safetensors`, and `models/`.

## 2. CI Loud-Fail vs. Local Fallback
- When `CI=true` (GitHub Actions), missing required production generation keys (`GEMINI_API_KEY`) MUST fail immediately with exit code `1` — never publish fallback content to production.
- Deterministic local fallback sheets are permitted ONLY when `CI != true` and `GEMINI_API_KEY` is unset so offline/local renders remain testable.

## 3. Copy & Shot-Direction Invariants
- Ban filler starters (`"Yeah"`, `"Okay"`, `"So"`, `"Um"`, `"Well"`, `"Basically"`) and lazy list transitions (`"First up"`, `"Next"`, `"Finally"`), as well as stuttering/repeated repo names.
- Enforce **Open-Close Loop Chaining** across all 5 scenes: every scene closes the curiosity loop opened by the prior beat while immediately opening a sharper question (`Scene 1 Hook Loop -> Scene 2 Answer + Loop 2 -> Scene 3 Answer + Loop 3 -> Scene 4 Answer + Loop 4 -> Scene 5 Payoff + Comment REPO`).
- Every scene in `director_sheet.json` and `timeline.json` must carry an explicit `visual_archetype` (`kinetic_hook`, `isometric_demo`, `benchmark_race`, `node_collapse`, `dm_mockup_cta`), `loop_node` (e.g., `["HOOK", "REPO 01", "REPO 02", "REPO 03", "UNLOCK"]`), dynamically populated `visual_payload` (zero hardcoded repo strings in `src/TechRepoCard.tsx`), and `shot_direction` (`camera_move`, `entry_physics`, `surface_mood`, `focal_target`, `transition_in`) with no consecutive duplicate `camera_move` or repeated scene layout.
- Format all spoken star counts `>= 1000` into natural speech (`1423` -> `"1.4K"`) in `narration_text` while keeping exact integer counts in HUD badges.
- Assign a `crimson_word` (`#E11D48`) per caption card so every beat highlights 1 high-impact trigger word.
- Enforce strict non-overlapping vertical zones inside `1080x1920` (`90px` horizontal safe margins):
  - **Top HUD:** `90–210px`
  - **Open-Close Loop Progress Rail:** `222–278px`
  - **Main Stage (`overflow: hidden`):** `295–1400px`
  - **Kinetic Captions:** `1440–1720px`
  - **Finale CTA:** `1735–1845px` (hidden during Scenes 1–4, slammed in only on Scene 5)

## 4. Natural Audio Mastering & Textured SFX Invariants
- Synthesize each scene as one continuous sentence through the 3-tier humanized CPU TTS waterfall:
  1. **Tier 1 (`chatterbox-tts`):** `ChatterboxTurboTTS.from_pretrained(device="cpu")` (using `assets/voices/narrator_ref.wav` only if present on disk).
  2. **Tier 2 (`pocket-tts`):** `TTSModel.load_model()` with `"hf://kyutai/tts-voices/alba-mackenna/casual.wav"` or local `.wav`/`.safetensors`.
  3. **Tier 3 (`kokoro-onnx`):** CPU fail-safe using a `40/60` `af_heart` + `am_adam` blended voice embedding.
- Strip `[...]` expression tags (`[sigh]`, `[chuckle]`) before `align_words_to_script()` (and before Tier 2/3 TTS synthesis) so tags never appear in displayed captions.
- Trim only dead silences `> 0.45s` and append a `250ms` trailing silence pad after the final word so endings never clip.
- Apply warm broadcast vocal chain (`highpass=f=65`, `180Hz` +2.5 dB warmth boost, `6500Hz` -3.0 dB de-ess cut, gentle `2.5:1` compression) mastered to `-14.0 LUFS` and `-1.0 dBFS` true peak with `-80ms` J-cut SFX pre-laps over a `-22 dB` rhythmic 118 BPM `tech_pulse_bed.wav`.
- Ban tonal sine-wave "microwave-ding" SFX (`ding.wav` must not exist); use textured noise/sub-bass assets (`whoosh_air.wav`, `sub_thump.wav`, `mech_click.wav`).

## 5. Mandatory Render Verification
- Every render test must export `out/cover.png` (`frame 36` via `npx remotion still`) alongside the MP4 (`1080x1920 @ 30fps`) and verify `-14.0 LUFS` integrated loudness and `-1.0 dBFS` true peak via `ffprobe` and `ffmpeg -af ebur128=peak=true,volumedetect`.
- Extract and visually inspect 5 PNG stills (one per `visual_archetype` scene) to verify the `222–278px` Loop Progress Rail, `#E11D48` crimson highlights, zero repeated layouts, `90px` safe margins, non-overlapping `1440–1720px` captions, and zero empty canvas before finishing.

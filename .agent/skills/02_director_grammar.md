# Skill 02: Re-Hook Director Grammar (`Future Signal AI`)

## Objective
Transform 3 curated GitHub repositories into a high-retention vertical Short/Reel (`1080x1920 @ 30fps`) where **every single shot is explicitly DIRECTED** with Open-Close Loop Chaining, 5 distinct full-bleed motion-graphics compositions (`visual_archetype`), dynamic `visual_payload` data, millisecond-locked pacing, 3-tier humanized CPU narration, and textured SFX.

## Open-Close Loop Chaining (Mandatory 5-Beat Arc)
Every scene MUST close the curiosity loop opened by the previous scene while immediately opening a sharper question for the next beat:
1. **Scene 1 (`kinetic_hook` — `0:00` Hook + `0:02` Re-Hook, `loop_node: "HOOK"`)**:
   - **Open Loop 1**: Pose the immediate cost/friction problem and promise 3 open-source replacements trending today.
   - Full-bleed giant kinetic typography (`130px` bold words slamming center-screen) + 3 floating SaaS subscription pills (`shatter_pills`) that physically crack/shatter and fall away. Zero terminal, zero flow boxes.
2. **Scene 2 (`isometric_demo` — `0:09` Repo #1 + `spotlight_invert` Contrast Jolt, `loop_node: "REPO 01"`)**:
   - **Close Loop 1 + Open Loop 2**: Deliver Repo #1 as the first answer, then tease why the next repo delivers an even bigger speed leap.
   - True 3D CSS isometric stage (`perspective(1200px) rotateX(18deg) rotateY(-14deg)`) responding to a live prompt cursor with macro camera zoom-in, plus a `55%` secondary beat illuminating stage nodes and pulsing the `LIVE` indicator.
3. **Scene 3 (`benchmark_race` — `0:16` Repo #2, `loop_node: "REPO 02"`)**:
   - **Close Loop 2 + Open Loop 3**: Deliver Repo #2's speed jump via full-canvas Before vs. After bar race, then tease the final drop that collapses the entire workflow stack.
4. **Scene 4 (`node_collapse` — `0:24` Repo #3 + `spotlight_invert` Contrast Jolt, `loop_node: "REPO 03"`)**:
   - **Close Loop 3 + Open Loop 4**: Collapse 18 orbiting code/file blocks into 1 glowing core + live `before_value -> after_value` counter, with a `55%` secondary beat triggering a shockwave ring and efficiency multiplier pill, then open the final unlock question.
5. **Scene 5 (`dm_mockup_cta` — `0:28+` Finale CTA, `loop_node: "UNLOCK"`)**:
   - **Close Loop 4 + Payoff**: Clean full-screen iOS/Instagram Comment-to-DM Mockup typing `"REPO"` -> pressing Send -> instant push notification (`"Future Signal AI sent you 3 GitHub links"`). Zero fake terminal.

## Non-Overlapping Vertical Zones (`1080x1920`, `90px` horizontal safe margins)
- **Top HUD**: `90–210px`
- **Open-Close Loop Progress Rail**: `222–278px` (minimalist off-white `#F4F4F2` track with active `#E11D48` crimson node + connecting progress line linking each closed loop to the next open loop)
- **Main Stage (`overflow: hidden`)**: `295–1400px`
- **Kinetic Captions Safe Zone**: `1440–1720px` (strictly isolated, bold 2–3 word chunks with 1 `#E11D48` crimson trigger word (`crimson_word`) per card)
- **Finale CTA Zone**: `1735–1845px` (hidden on Scenes 1–4; slammed ONLY on Scene 5)

## Strict Copy, Platform Copy & Audio Rules
1. **Title & Platform Copy**:
   - `title`: 45–58 characters total, high curiosity/utility, **zero** trailing ellipsis (`...`).
   - `platform_copy`: `{ yt_title, yt_description, yt_tags, yt_pinned_comment, ig_caption, encore_alt_caption }` generated dynamically from the 3 repos:
     * `yt_description`: 2–3 sentence summary + full clickable `https://github.com/<owner>/<repo>` URLs for all 3 repos + `#Shorts`.
     * `yt_pinned_comment` (and top-level `pinned_comment`): Direct clickable links (`"Direct links to today's 3 open-source AI repos:\n1. https://github.com/...\n2. https://github.com/...\n3. https://github.com/..."`) — never `"Comment REPO"` on YouTube.
     * `ig_caption` & `encore_alt_caption`: Primary `"Comment REPO"` DM trigger CTA + 5 niche hashtags.
2. **Spoken Star Counts & Spoken `"repo"` Pronunciation**: Format all spoken star counts `>= 1000` into natural speech (`1423` -> `"1.4K"`) and keep `"repo"` / `"repos"` lowercase in `narration_text` so TTS pronounces them as words, while keeping exact integer `stars` in HUD badges and `"REPO"` uppercase in `visual_payload`, `crimson_word`, and CTA badges.
3. **3-Tier Humanized CPU TTS Waterfall**:
   - Synthesize each scene as ONE continuous utterance via:
     1. **Tier 1 (`chatterbox-tts`)**: `ChatterboxTurboTTS.from_pretrained(device="cpu")` (with optional `assets/voices/narrator_ref.wav`). Supports expressive `[sigh]`, `[chuckle]` tags in TTS input.
     2. **Tier 2 (`pocket-tts`)**: `TTSModel.load_model()` with `POCKET_TTS_VOICE` (default `"marius"`, falling back to `"javert"`, `"alba"`) or local `.wav`/`.safetensors`.
     3. **Tier 3 (`kokoro-onnx`)**: Offline/CI CPU fail-safe using `af_heart` + `am_adam` (`40/60` blended voice embedding).
   - Call `normalize_text_for_tts()` right before synthesis (converting `\bREPO\b` -> `"repo"`, `\bREPOS\b` -> `"repos"`, `\bSaaS\b` -> `"sass"`, and stripping `[...]` tags when `tier != "chatterbox"`), and strip `[...]` expression tags before `align_words_to_script()` so tags never appear in displayed captions.
   - Strip only dead silences `> 0.45s` and append a **`250ms` trailing silence pad** after the final word.
4. **Banned Filler Starters & Lazy List Transitions**:
   - NEVER start any scene or sentence with filler starters: `"Yeah"`, `"Okay"`, `"So"`, `"Um"`, `"Well"`, or `"Basically"`.
   - NEVER use lazy list transitions: `"First up"`, `"Next"`, or `"Finally"`.
   - NEVER stutter or repeat a repo name immediately after introducing it.
5. **Textured Noise/Sub-Bass SFX Only (NO `ding.wav`)**: Every scene specifies `sfx_triggers: [{keyword, sfx_file, offset_ms}]` using ONLY `whoosh_air.wav`, `sub_thump.wav`, `mech_click.wav` with `-80ms` default J-cut pre-lap over a `-22 dB` 118 BPM `tech_pulse_bed.wav`, mastered to `-14.0 LUFS` / `-1.0 dBFS` true peak.

## Mandatory `shot_direction` & `visual_payload` Per Scene
Every scene in `work/director_sheet.json` MUST include:
- `loop_node`: `'HOOK' | 'REPO 01' | 'REPO 02' | 'REPO 03' | 'UNLOCK'`
- `visual_archetype`: `'kinetic_hook' | 'isometric_demo' | 'benchmark_race' | 'node_collapse' | 'dm_mockup_cta'`
- `visual_payload`: structured object matching the scene's `visual_archetype` (never hardcoded in React).
- `shot_direction`:
  - `camera_move`: `'snap_push' | 'whip_left' | 'whip_right' | 'dolly_pull' | 'impact_shake'` (**never** repeat on consecutive shots).
  - `entry_physics`: `'anticipation_overshoot' | 'whip_smear' | 'slam_settle'`.
  - `surface_mood`: `'apple_light' | 'spotlight_invert' | 'terminal_dark'` (force `'spotlight_invert'` on Re-Hook scenes 2 & 4).
  - `focal_target`: `'header' | 'terminal' | 'flow_nodes' | 'cta'`.
  - `transition_in`: `'whip_cut' | 'zoom_through' | 'flash_cut'`.

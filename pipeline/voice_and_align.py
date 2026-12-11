#!/usr/bin/env python3
"""
Module 3: Millisecond Audio & SFX Engine (pipeline/voice_and_align.py)
- Synthesizes each scene as ONE continuous sentence through a 3-tier humanized CPU TTS waterfall:
  1) Tier 1: chatterbox-tts (Expressive Drama, optional assets/voices/narrator_ref.wav, supports [sigh]/[chuckle])
  2) Tier 2: pocket-tts (Ultra-Fast CPU Native)
  3) Tier 3: kokoro-onnx (Instant Offline/CI Fail-Safe: af_heart + am_adam 40/60 blend)
  (plus emergency edge-tts fallback only if all 3 tiers fail)
- Strips [...] expression tags before caption alignment so tags never appear in displayed captions
- Relaxes FFmpeg silenceremove to only trim dead gaps > 0.45s + appends 250ms trailing silence pad
- Runs faster-whisper (tiny.en CPU) for exact millisecond word timestamps
- Replaces tonal sine-wave beeps (deletes ding.wav) with textured noise/sub-bass SFX:
  whoosh_air.wav, sub_thump.wav, mech_click.wav, and 118 BPM tech_pulse_bed.wav
- Applies warm broadcast vocal EQ + compression, mixes SFX + -22 dB bed
- Two-pass loudnorm masters to -14 LUFS, -1.0 dB true peak -> work/master_audio.wav
- Emits work/timeline.json (and syncs public/timeline.json + public/master_audio.wav)
"""

from __future__ import annotations

import asyncio
import difflib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import wave
from pathlib import Path
from typing import Any

import numpy as np
import requests
from faster_whisper import WhisperModel

try:
    import edge_tts  # Emergency last-resort fallback only
except ImportError:
    edge_tts = None  # type: ignore[assignment]

ROOT_DIR = Path(__file__).resolve().parent.parent
WORK_DIR = ROOT_DIR / "work"
PUBLIC_DIR = ROOT_DIR / "public"
SFX_DIR = ROOT_DIR / "assets" / "sfx"
MODELS_DIR = ROOT_DIR / "models" / "kokoro"
NARRATOR_REF_WAV = ROOT_DIR / "assets" / "voices" / "narrator_ref.wav"
NARRATOR_REF_SAFETENSORS = ROOT_DIR / "assets" / "voices" / "narrator_ref.safetensors"

DIRECTOR_PATH = WORK_DIR / "director_sheet.json"
TIMELINE_PATH = WORK_DIR / "timeline.json"
MASTER_AUDIO_PATH = WORK_DIR / "master_audio.wav"

SAMPLE_RATE = 48000
FPS = 30
WIDTH = 1080
HEIGHT = 1920
TRAILING_PAD_MS = 250

KOKORO_MODEL_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.int8.onnx"
KOKORO_VOICES_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin"
POCKET_VOICE_FALLBACKS = ("marius", "javert", "alba")

LEGACY_SFX_FILES = ("ding.wav", "pop.wav", "whoosh.wav", "boom.wav", "tick.wav")
LEGACY_SFX_MAP = {
    "ding.wav": "mech_click.wav",
    "pop.wav": "mech_click.wav",
    "tick.wav": "mech_click.wav",
    "whoosh.wav": "whoosh_air.wav",
    "boom.wav": "sub_thump.wav",
}
TEXTURAL_SFX_FILES = ("whoosh_air.wav", "sub_thump.wav", "mech_click.wav", "tech_pulse_bed.wav")

VOICE_CANDIDATES = [
    "en-US-AndrewMultilingualNeural",
    "Microsoft Server Speech Text to Speech Voice (en-US, AndrewMultilingualNeural)",
    "en-US-AndrewNeural",
    "en-US-GuyNeural",
]

STOPWORDS = {
    "a", "an", "the", "and", "or", "of", "to", "in", "on", "for", "with",
    "is", "are", "this", "that", "it", "your", "you", "from", "by", "into",
}


def _run(cmd: list[str], capture: bool = True) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        cmd,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.PIPE if capture else None,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"Command failed ({proc.returncode}): {' '.join(cmd)}\nSTDERR:\n{proc.stderr}"
        )
    return proc


def _wav_duration_ms(wav_path: Path) -> int:
    with wave.open(str(wav_path), "rb") as wf:
        frames = wf.getnframes()
        rate = wf.getframerate()
        return int(round((frames / rate) * 1000.0))


def _write_stereo_wav(path: Path, mono_or_stereo: np.ndarray, sample_rate: int = SAMPLE_RATE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    arr = np.asarray(mono_or_stereo, dtype=np.float64)
    if arr.ndim == 1:
        clipped = np.clip(arr, -0.98, 0.98)
        pcm16 = (clipped * 32767.0).astype(np.int16)
        interleaved = np.column_stack([pcm16, pcm16]).ravel()
    elif arr.ndim == 2 and arr.shape[1] == 2:
        clipped = np.clip(arr, -0.98, 0.98)
        interleaved = (clipped * 32767.0).astype(np.int16).ravel()
    else:
        raise ValueError(f"Unsupported audio array shape: {arr.shape}")

    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(interleaved.tobytes())


def _pink_noise(n: int, seed: int) -> np.ndarray:
    """Generate deterministic 1/f pink noise via spectral shaping."""
    rng = np.random.default_rng(seed)
    white = rng.normal(0.0, 1.0, n)
    spec = np.fft.rfft(white)
    freqs = np.fft.rfftfreq(n, d=1.0 / SAMPLE_RATE)
    scale = np.ones_like(freqs)
    nonzero = freqs > 0
    scale[nonzero] = 1.0 / np.sqrt(freqs[nonzero])
    scale[0] = 0.0
    pink = np.fft.irfft(spec * scale, n=n)
    std = float(np.std(pink)) or 1.0
    return pink / std


def _svf_bandpass_sweep(x: np.ndarray, freq_curve: np.ndarray, q: float = 1.35) -> np.ndarray:
    """Time-varying Chamberlin state-variable bandpass filter (zero pitched resonance)."""
    n = len(x)
    out = np.zeros(n, dtype=np.float64)
    low = 0.0
    band = 0.0
    damp = 1.0 / max(0.5, q)
    for i in range(n):
        f = 2.0 * math.sin(math.pi * min(float(freq_curve[i]), SAMPLE_RATE * 0.24) / SAMPLE_RATE)
        high = float(x[i]) - low - damp * band
        band += f * high
        low += f * band
        out[i] = band
    return out


def _static_bandpass(x: np.ndarray, center_hz: float, q: float = 1.2) -> np.ndarray:
    freqs = np.full(len(x), center_hz, dtype=np.float64)
    return _svf_bandpass_sweep(x, freqs, q=q)


def ensure_procedural_sfx() -> None:
    """
    Delete any legacy tonal sine-wave SFX (especially ding.wav) and generate
    layered, filtered noise/sub-bass sound design assets in assets/sfx/.
    """
    SFX_DIR.mkdir(parents=True, exist_ok=True)
    sr = SAMPLE_RATE

    for legacy_name in LEGACY_SFX_FILES:
        legacy_path = SFX_DIR / legacy_name
        if legacy_path.exists():
            legacy_path.unlink()

    # 1. whoosh_air.wav: band-passed pink noise sweep (200Hz -> 1800Hz -> 300Hz, 220ms)
    whoosh_path = SFX_DIR / "whoosh_air.wav"
    if not whoosh_path.exists():
        dur = 0.220
        n = int(round(sr * dur))
        u = np.linspace(0.0, 1.0, n, endpoint=False)
        pink = _pink_noise(n, seed=101)
        # Smooth upward then downward sweep: 200 -> 1800 -> 300 Hz
        freq_curve = np.where(
            u < 0.45,
            200.0 + (1800.0 - 200.0) * np.sin((u / 0.45) * (math.pi / 2.0)),
            300.0 + (1800.0 - 300.0) * np.cos(((u - 0.45) / 0.55) * (math.pi / 2.0)),
        )
        swept = _svf_bandpass_sweep(pink, freq_curve, q=1.25)
        env = (np.sin(math.pi * u) ** 1.25) * np.minimum(u / 0.04, 1.0)
        sig = swept * env
        peak = float(np.max(np.abs(sig))) or 1.0
        sig = 0.78 * sig / peak
        # Subtle stereo width via 1.5ms micro-decorrelation
        shift = int(sr * 0.0015)
        right = np.roll(sig, shift)
        right[:shift] = 0.0
        _write_stereo_wav(whoosh_path, np.column_stack([sig, right]), sr)

    # 2. sub_thump.wav: tight 55Hz-to-35Hz pitch-drop kick (140ms) for scene slams
    thump_path = SFX_DIR / "sub_thump.wav"
    if not thump_path.exists():
        dur = 0.140
        n = int(round(sr * dur))
        t = np.linspace(0.0, dur, n, endpoint=False)
        freq = 35.0 + 20.0 * np.exp(-t * 38.0)
        phase = 2.0 * math.pi * np.cumsum(freq) / sr
        attack = np.minimum(t / 0.004, 1.0)
        tail_fade = 1.0 - np.maximum(0.0, (t - 0.105) / 0.035)
        env = attack * np.exp(-t * 20.0) * np.clip(tail_fade, 0.0, 1.0)
        # Very subtle low-passed transient tap (zero metallic click)
        tap_noise = _static_bandpass(_pink_noise(n, seed=202), center_hz=180.0, q=0.9)
        tap = 0.16 * tap_noise * np.exp(-t * 280.0)
        sig = 0.86 * np.sin(phase) * env + tap
        peak = float(np.max(np.abs(sig))) or 1.0
        _write_stereo_wav(thump_path, 0.86 * sig / peak, sr)

    # 3. mech_click.wav: ultra-short 18ms filtered transient noise burst (mechanical key/shutter click)
    click_path = SFX_DIR / "mech_click.wav"
    if not click_path.exists():
        dur = 0.018
        n = int(round(sr * dur))
        t = np.linspace(0.0, dur, n, endpoint=False)
        rng = np.random.default_rng(303)
        raw_noise = rng.normal(0.0, 1.0, n)
        body_bp = _static_bandpass(raw_noise, center_hz=2600.0, q=1.1)
        air_bp = _static_bandpass(raw_noise, center_hz=5200.0, q=1.0)
        attack = np.minimum(t / 0.0008, 1.0)
        tail_fade = 1.0 - np.maximum(0.0, (t - 0.013) / 0.005)
        env = attack * np.exp(-t * 250.0) * np.clip(tail_fade, 0.0, 1.0)
        sig = (0.68 * body_bp + 0.32 * air_bp) * env
        peak = float(np.max(np.abs(sig))) or 1.0
        _write_stereo_wav(click_path, 0.80 * sig / peak, sr)

    # 4. tech_pulse_bed.wav: subtle dark-minimal 118 BPM rhythmic sub-pulse + soft hi-hat texture
    bed_path = SFX_DIR / "tech_pulse_bed.wav"
    if not bed_path.exists():
        bpm = 118.0
        beat_sec = 60.0 / bpm
        num_beats = 72  # ~36.61s seamless pattern (looped cleanly if longer)
        dur = num_beats * beat_sec
        n = int(round(sr * dur))
        t = np.linspace(0.0, dur, n, endpoint=False)

        # Warm sub-bass pulse on every quarter beat (55Hz -> 42Hz soft envelope)
        sub_layer = np.zeros(n, dtype=np.float64)
        hat_layer = np.zeros(n, dtype=np.float64)

        hat_noise = _static_bandpass(_pink_noise(n, seed=404), center_hz=6800.0, q=1.4)
        pulse_len = int(sr * 0.19)
        pt = np.linspace(0.0, 0.19, pulse_len, endpoint=False)
        p_freq = 42.0 + 16.0 * np.exp(-pt * 28.0)
        p_phase = 2.0 * math.pi * np.cumsum(p_freq) / sr
        p_env = np.minimum(pt / 0.008, 1.0) * np.exp(-pt * 15.0) * (1.0 - (pt / 0.19) ** 4)
        single_pulse = 0.55 * np.sin(p_phase) * p_env

        for b in range(num_beats):
            start_idx = int(round(b * beat_sec * sr))
            end_idx = min(n, start_idx + pulse_len)
            seg_n = end_idx - start_idx
            if seg_n > 0:
                accent = 1.0 if (b % 4 == 0) else 0.78
                sub_layer[start_idx:end_idx] += accent * single_pulse[:seg_n]

            # Off-beat soft hi-hat texture (eighth-note offbeat + subtle 16th ghost)
            off_idx = int(round((b + 0.5) * beat_sec * sr))
            hat_len = int(sr * 0.032)
            if off_idx + hat_len < n:
                ht = np.linspace(0.0, 0.032, hat_len, endpoint=False)
                h_env = np.minimum(ht / 0.0015, 1.0) * np.exp(-ht * 130.0)
                hat_layer[off_idx : off_idx + hat_len] += 0.16 * h_env

            ghost_idx = int(round((b + 0.75) * beat_sec * sr))
            ghost_len = int(sr * 0.020)
            if (b % 2 == 1) and ghost_idx + ghost_len < n:
                gt = np.linspace(0.0, 0.020, ghost_len, endpoint=False)
                g_env = np.minimum(gt / 0.0015, 1.0) * np.exp(-gt * 180.0)
                hat_layer[ghost_idx : ghost_idx + ghost_len] += 0.09 * g_env

        hat_sig = hat_noise * hat_layer
        # Minimal dark root harmonic warmth underneath
        dark_pad = 0.10 * np.sin(2.0 * math.pi * 65.41 * t) + 0.05 * np.sin(2.0 * math.pi * 98.00 * t)
        bed = sub_layer + hat_sig + dark_pad
        peak = float(np.max(np.abs(bed))) or 1.0
        bed = 0.65 * bed / peak
        _write_stereo_wav(bed_path, bed, sr)


def _generate_silence_wav(path: Path, duration_ms: int) -> None:
    n = max(1, int(round(SAMPLE_RATE * (duration_ms / 1000.0))))
    _write_stereo_wav(path, np.zeros(n, dtype=np.float64), SAMPLE_RATE)


def _plain_script_text(text: str, strip_expression_tags: bool = True) -> str:
    cleaned = re.sub(r"<[^>]+>", " ", text)
    if strip_expression_tags:
        cleaned = re.sub(r"\[[^\]]+\]", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def normalize_text_for_tts(text: str, tier: str) -> str:
    """
    Normalize narration text right before TTS synthesis without mutating caption text:
    - Convert standalone uppercase REPO / REPOS -> repo / repos and SaaS -> sass
      so pocket-tts and kokoro-onnx pronounce them naturally instead of spelling letters.
    - When tier != 'chatterbox' (and != 'chatterbox-tts'), strip [...] paralinguistic tags.
    - Collapse extra whitespace cleanly.
    """
    cleaned = re.sub(r"<[^>]+>", " ", text)
    cleaned = re.sub(r"\bREPOS\b", "repos", cleaned)
    cleaned = re.sub(r"\bREPO\b", "repo", cleaned)
    cleaned = re.sub(r"\bSaaS\b", "sass", cleaned)

    tier_norm = tier.strip().lower()
    if tier_norm not in {"chatterbox", "chatterbox-tts"}:
        cleaned = re.sub(r"\[[^\]]+\]", " ", cleaned)

    return re.sub(r"\s+", " ", cleaned).strip()


def clean_narration_for_tts(text: str, preserve_expression_tags: bool = False) -> str:
    """
    Normalize narration into a single continuous utterance with zero XML/SSML break tags.
    Set preserve_expression_tags=True for Tier 1 (chatterbox-tts) to retain [sigh]/[chuckle];
    default False strips [...] tags for captions, alignment, and Tier 2/3 TTS.
    """
    return _plain_script_text(text, strip_expression_tags=not preserve_expression_tags)


def _write_mono_float_wav(path: Path, samples: np.ndarray, sample_rate: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    arr = np.asarray(samples, dtype=np.float32).squeeze()
    if arr.ndim > 1:
        arr = arr.mean(axis=0 if arr.shape[0] <= 2 else 1)
    peak = float(np.max(np.abs(arr))) if arr.size else 0.0
    if peak > 1.0:
        arr = arr / peak
    pcm16 = (np.clip(arr, -0.99, 0.99) * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(int(sample_rate))
        wf.writeframes(pcm16.tobytes())


def _download_file_if_missing(url: str, dest: Path, timeout: int = 120) -> Path:
    if dest.exists() and dest.stat().st_size > 1024:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with requests.get(url, stream=True, timeout=timeout) as resp:
        resp.raise_for_status()
        with tmp.open("wb") as fh:
            for chunk in resp.iter_content(chunk_size=1024 * 128):
                if chunk:
                    fh.write(chunk)
    tmp.replace(dest)
    return dest


def _ensure_kokoro_assets() -> tuple[Path, Path]:
    fp32_path = MODELS_DIR / "kokoro-v1.0.onnx"
    int8_path = MODELS_DIR / "kokoro-v1.0.int8.onnx"
    voices_path = MODELS_DIR / "voices-v1.0.bin"
    model_path = fp32_path if (fp32_path.exists() and fp32_path.stat().st_size > 1024) else int8_path
    if not (model_path.exists() and model_path.stat().st_size > 1024):
        model_path = _download_file_if_missing(KOKORO_MODEL_URL, int8_path)
    _download_file_if_missing(KOKORO_VOICES_URL, voices_path)
    return model_path, voices_path


class _HumanizedTTSWaterfall:
    """
    Resilient 3-tier open-source CPU TTS waterfall:
      Tier 1: chatterbox-tts (Expressive Drama, supports [sigh]/[chuckle])
      Tier 2: pocket-tts (Ultra-Fast CPU Native)
      Tier 3: kokoro-onnx (Instant Offline/CI Fail-Safe, 40/60 af_heart + am_adam)
    """

    def __init__(self, forced_tier: str | None = None) -> None:
        self.forced_tier = (forced_tier or os.environ.get("TTS_TIER", "auto")).strip().lower()
        self.tier_name: str = ""
        self.voice_label: str = ""
        self._chatterbox_model: Any = None
        self._pocket_model: Any = None
        self._pocket_state: Any = None
        self._kokoro: Any = None
        self._kokoro_voice: Any = None

    def _init_tier1_chatterbox(self) -> bool:
        try:
            from chatterbox.tts_turbo import ChatterboxTurboTTS  # type: ignore[import-not-found]
        except Exception as exc:
            print(f"[TTS Tier 1 chatterbox-tts] Not available ({exc}); falling back to Tier 2.", file=sys.stderr)
            return False
        try:
            self._chatterbox_model = ChatterboxTurboTTS.from_pretrained(device="cpu")
            self.tier_name = "chatterbox-tts"
            ref = "narrator_ref.wav" if NARRATOR_REF_WAV.exists() else "builtin-default"
            self.voice_label = f"chatterbox-turbo:{ref}"
            return True
        except Exception as exc:
            print(f"[TTS Tier 1 chatterbox-tts] Init failed ({exc}); falling back to Tier 2.", file=sys.stderr)
            return False

    def _init_tier2_pocket(self) -> bool:
        try:
            from pocket_tts import TTSModel  # type: ignore[import-not-found]
        except Exception as exc:
            print(f"[TTS Tier 2 pocket-tts] Not available ({exc}); falling back to Tier 3.", file=sys.stderr)
            return False
        try:
            model = TTSModel.load_model()
            preferred_voice = os.getenv("POCKET_TTS_VOICE", "marius").strip() or "marius"
            prompt_candidates: list[str] = []
            if NARRATOR_REF_SAFETENSORS.exists():
                prompt_candidates.append(str(NARRATOR_REF_SAFETENSORS))
            if NARRATOR_REF_WAV.exists():
                prompt_candidates.append(str(NARRATOR_REF_WAV))
            for voice_name in (preferred_voice, *POCKET_VOICE_FALLBACKS):
                if voice_name not in prompt_candidates:
                    prompt_candidates.append(voice_name)

            voice_state = None
            chosen_prompt = ""
            last_exc: Exception | None = None
            for cand in prompt_candidates:
                try:
                    voice_state = model.get_state_for_audio_prompt(cand)
                    chosen_prompt = cand
                    break
                except Exception as exc:
                    last_exc = exc
                    continue

            if voice_state is None:
                raise RuntimeError(f"Could not initialize pocket-tts voice state ({last_exc})")

            self._pocket_model = model
            self._pocket_state = voice_state
            self.tier_name = "pocket-tts"
            short_prompt = Path(chosen_prompt).name if ("/" in chosen_prompt or "\\" in chosen_prompt) else chosen_prompt
            self.voice_label = f"pocket-tts:{short_prompt}"
            return True
        except Exception as exc:
            print(f"[TTS Tier 2 pocket-tts] Init failed ({exc}); falling back to Tier 3.", file=sys.stderr)
            return False

    def _init_tier3_kokoro(self) -> bool:
        try:
            os.environ.setdefault("ONNX_PROVIDER", "CPUExecutionProvider")
            from kokoro_onnx import Kokoro  # type: ignore[import-not-found]
            model_path, voices_path = _ensure_kokoro_assets()
            kokoro = Kokoro(str(model_path), str(voices_path))
            blended_voice = 0.40 * kokoro.get_voice_style("af_heart") + 0.60 * kokoro.get_voice_style("am_adam")
            self._kokoro = kokoro
            self._kokoro_voice = blended_voice
            self.tier_name = "kokoro-onnx"
            self.voice_label = "kokoro-onnx:af_heart(0.40)+am_adam(0.60)"
            return True
        except Exception as exc:
            print(f"[TTS Tier 3 kokoro-onnx] Init failed ({exc}).", file=sys.stderr)
            return False

    def ensure_initialized(self) -> str:
        if self.tier_name:
            return self.tier_name

        order_map = {
            "chatterbox": (self._init_tier1_chatterbox, self._init_tier2_pocket, self._init_tier3_kokoro),
            "chatterbox-tts": (self._init_tier1_chatterbox, self._init_tier2_pocket, self._init_tier3_kokoro),
            "pocket": (self._init_tier2_pocket, self._init_tier3_kokoro),
            "pocket-tts": (self._init_tier2_pocket, self._init_tier3_kokoro),
            "kokoro": (self._init_tier3_kokoro,),
            "kokoro-onnx": (self._init_tier3_kokoro,),
            "auto": (self._init_tier1_chatterbox, self._init_tier2_pocket, self._init_tier3_kokoro),
        }
        loaders = order_map.get(self.forced_tier, order_map["auto"])
        for loader in loaders:
            if loader():
                return self.tier_name

        if edge_tts is not None:
            self.tier_name = "edge-tts-emergency"
            self.voice_label = VOICE_CANDIDATES[0]
            return self.tier_name
        raise RuntimeError("All TTS tiers (chatterbox-tts, pocket-tts, kokoro-onnx, edge-tts) failed to initialize.")

    def synthesize_scene_audio(self, raw_text: str, out_audio: Path) -> tuple[Path, str, str]:
        self.ensure_initialized()

        if self.tier_name == "chatterbox-tts":
            try:
                tts_text = normalize_text_for_tts(raw_text, tier="chatterbox")
                if NARRATOR_REF_WAV.exists():
                    wav = self._chatterbox_model.generate(tts_text, audio_prompt_path=str(NARRATOR_REF_WAV))
                else:
                    wav = self._chatterbox_model.generate(tts_text)
                arr = wav.detach().cpu().numpy() if hasattr(wav, "detach") else np.asarray(wav)
                sr = int(getattr(self._chatterbox_model, "sr", 24000))
                wav_path = out_audio.with_suffix(".wav")
                _write_mono_float_wav(wav_path, arr, sr)
                return wav_path, self.voice_label, self.tier_name
            except Exception as exc:
                print(f"[TTS Tier 1 chatterbox-tts] Synthesis failed ({exc}); degrading to Tier 2/3.", file=sys.stderr)
                self.tier_name = ""
                if not self._init_tier2_pocket():
                    self._init_tier3_kokoro()

        if self.tier_name == "pocket-tts":
            try:
                clean_text = normalize_text_for_tts(raw_text, tier="pocket-tts")
                audio = self._pocket_model.generate_audio(
                    self._pocket_state,
                    clean_text,
                    frames_after_eos=4,
                    copy_state=True,
                )
                arr = audio.detach().cpu().numpy() if hasattr(audio, "detach") else np.asarray(audio)
                sr = int(getattr(self._pocket_model, "sample_rate", 24000))
                wav_path = out_audio.with_suffix(".wav")
                _write_mono_float_wav(wav_path, arr, sr)
                return wav_path, self.voice_label, self.tier_name
            except Exception as exc:
                print(f"[TTS Tier 2 pocket-tts] Synthesis failed ({exc}); degrading to Tier 3.", file=sys.stderr)
                self.tier_name = ""
                self._init_tier3_kokoro()

        if self.tier_name == "kokoro-onnx":
            clean_text = normalize_text_for_tts(raw_text, tier="kokoro-onnx")
            samples, sr = self._kokoro.create(
                clean_text,
                voice=self._kokoro_voice,
                speed=1.06,
                lang="en-us",
            )
            wav_path = out_audio.with_suffix(".wav")
            _write_mono_float_wav(wav_path, samples, int(sr))
            return wav_path, self.voice_label, self.tier_name

        # Emergency edge-tts fallback
        clean_text = normalize_text_for_tts(raw_text, tier="edge-tts")
        mp3_path = out_audio.with_suffix(".mp3")
        voice = asyncio.run(_synthesize_scene_mp3(clean_text, mp3_path))
        return mp3_path, voice, "edge-tts-emergency"

    def synthesize_scene(self, raw_text: str, out_audio: Path) -> tuple[Path, str, str]:
        return self.synthesize_scene_audio(raw_text, out_audio)


async def _synthesize_scene_mp3(text: str, out_mp3: Path) -> str:
    if edge_tts is None:
        raise RuntimeError("edge-tts is not installed.")
    last_err: Exception | None = None
    for voice in VOICE_CANDIDATES:
        for attempt in range(2):
            try:
                comm = edge_tts.Communicate(text, voice=voice, rate="+6%")
                await comm.save(str(out_mp3))
                if out_mp3.exists() and out_mp3.stat().st_size > 200:
                    return voice
            except Exception as exc:
                last_err = exc
                if attempt == 0:
                    await asyncio.sleep(0.5)
    raise RuntimeError(f"All edge-tts voice attempts failed. Last error: {last_err}")


def synthesize_and_clean_scenes(
    scenes: list[dict[str, Any]],
    tmp_dir: Path,
    forced_tier: str | None = None,
) -> tuple[Path, list[dict[str, Any]], str]:
    """
    Synthesize each scene as ONE continuous sentence via the 3-tier humanized CPU TTS waterfall
    (chatterbox-tts -> pocket-tts -> kokoro-onnx), strip only dead silences > 0.45s via FFmpeg
    silenceremove, append a 250ms trailing silence pad after the final word, and assemble
    work/speech_clean.wav with crisp 150ms inter-scene breaths.
    """
    tmp_dir.mkdir(parents=True, exist_ok=True)
    concat_parts: list[Path] = []
    scene_spans: list[dict[str, Any]] = []
    cursor_ms = 0

    tts = _HumanizedTTSWaterfall(forced_tier=forced_tier)
    tts.ensure_initialized()
    used_voice = tts.voice_label

    # 120ms pre-roll silence so 0.0s SFX pre-laps or initial attack never clip
    preroll_wav = tmp_dir / "preroll.wav"
    _generate_silence_wav(preroll_wav, 120)
    concat_parts.append(preroll_wav)
    cursor_ms += _wav_duration_ms(preroll_wav)

    for idx, sc in enumerate(scenes):
        raw_narration = str(sc["narration_text"])
        caption_text = clean_narration_for_tts(raw_narration, preserve_expression_tags=False)
        raw_audio_base = tmp_dir / f"{sc['id']}_full"
        clean_wav = tmp_dir / f"{sc['id']}_clean.wav"
        raw_audio_path, used_voice, _used_tier = tts.synthesize_scene_audio(raw_narration, raw_audio_base)

        # Only strip dead gaps > 0.45s so natural mid-sentence breaths remain intact
        _run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(raw_audio_path),
                "-af",
                (
                    "silenceremove=start_periods=1:start_duration=0.02:start_threshold=-46dB:"
                    "stop_periods=-1:stop_duration=0.45:stop_threshold=-46dB"
                ),
                "-ar",
                str(SAMPLE_RATE),
                "-ac",
                "2",
                "-c:a",
                "pcm_s16le",
                str(clean_wav),
            ]
        )

        scene_start_ms = cursor_ms
        scene_dur_ms = _wav_duration_ms(clean_wav)
        concat_parts.append(clean_wav)
        cursor_ms += scene_dur_ms
        scene_end_ms = cursor_ms

        scene_spans.append(
            {
                **sc,
                "narration_text": caption_text,
                "start_ms": scene_start_ms,
                "end_ms": scene_end_ms,
                "start_frame": int(round((scene_start_ms / 1000.0) * FPS)),
                "end_frame": int(round((scene_end_ms / 1000.0) * FPS)),
            }
        )

        # Crisp 150ms breathing gap between scenes; 250ms trailing silence pad after final word
        gap_ms = TRAILING_PAD_MS if idx == len(scenes) - 1 else 150
        gap_wav = tmp_dir / f"{sc['id']}_gap.wav"
        _generate_silence_wav(gap_wav, gap_ms)
        concat_parts.append(gap_wav)
        cursor_ms += _wav_duration_ms(gap_wav)

    # Stretch scene_1 start_ms back to 0 so cover/scene 1 owns frame 0
    if scene_spans:
        scene_spans[0]["start_ms"] = 0
        scene_spans[0]["start_frame"] = 0
        for i in range(1, len(scene_spans)):
            scene_spans[i - 1]["end_ms"] = scene_spans[i]["start_ms"]
            scene_spans[i - 1]["end_frame"] = scene_spans[i]["start_frame"]
        scene_spans[-1]["end_ms"] = cursor_ms
        scene_spans[-1]["end_frame"] = int(round((cursor_ms / 1000.0) * FPS))

    concat_list = tmp_dir / "concat.txt"
    concat_lines = [f"file '{p.as_posix()}'" for p in concat_parts]
    concat_list.write_text("\n".join(concat_lines), encoding="utf-8")

    speech_clean = WORK_DIR / "speech_clean.wav"
    _run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_list),
            "-ar",
            str(SAMPLE_RATE),
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(speech_clean),
        ]
    )
    return speech_clean, scene_spans, used_voice


def transcribe_words_ms(speech_wav: Path, initial_prompt: str | None = None) -> list[dict[str, Any]]:
    """Run faster-whisper tiny.en on CPU for exact millisecond word timestamps."""
    whisper_wav = speech_wav.parent / "speech_16k_mono.wav"
    _run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(speech_wav),
            "-ar",
            "16000",
            "-ac",
            "1",
            "-c:a",
            "pcm_s16le",
            str(whisper_wav),
        ]
    )
    with wave.open(str(whisper_wav), "rb") as wf:
        raw_frames = wf.readframes(wf.getnframes())
    audio_np = np.frombuffer(raw_frames, dtype=np.int16).astype(np.float32) / 32768.0

    model = WhisperModel("tiny.en", device="cpu", compute_type="int8")
    segments, _info = model.transcribe(
        audio_np,
        language="en",
        word_timestamps=True,
        vad_filter=False,
        initial_prompt=initial_prompt or None,
    )
    words: list[dict[str, Any]] = []
    for seg in segments:
        if not seg.words:
            continue
        for w in seg.words:
            token = w.word.strip()
            if not token:
                continue
            start_ms = max(0, int(round(w.start * 1000.0)))
            end_ms = max(start_ms + 40, int(round(w.end * 1000.0)))
            words.append(
                {
                    "word": token,
                    "clean": re.sub(r"[^a-z0-9]", "", token.lower()),
                    "start_ms": start_ms,
                    "end_ms": end_ms,
                }
            )
    return words


def _distribute_span(
    tokens: list[dict[str, str]],
    span_start_ms: int,
    span_end_ms: int,
) -> list[dict[str, Any]]:
    span_end_ms = max(span_start_ms + 40 * len(tokens), span_end_ms)
    weights = [max(2, len(t["clean"]) or len(t["word"])) for t in tokens]
    total_w = max(1, sum(weights))
    total_dur = span_end_ms - span_start_ms
    out: list[dict[str, Any]] = []
    acc = 0
    for idx, t in enumerate(tokens):
        w_start = span_start_ms + int(round((acc / total_w) * total_dur))
        acc += weights[idx]
        w_end = span_start_ms + int(round((acc / total_w) * total_dur))
        w_end = max(w_start + 40, w_end)
        out.append(
            {
                "word": t["word"],
                "clean": t["clean"],
                "start_ms": w_start,
                "end_ms": w_end,
            }
        )
    return out


def align_words_to_script(
    scene_spans: list[dict[str, Any]],
    whisper_words: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Align Whisper millisecond timestamps to exact ground-truth narration_text tokens
    per scene so repo names and numbers render accurately without Whisper neologism typos
    while keeping millisecond-accurate timing.
    """
    aligned: list[dict[str, Any]] = []
    for sc in scene_spans:
        sc_start = int(sc["start_ms"])
        sc_end = int(sc["end_ms"])
        plain = _plain_script_text(sc.get("narration_text", ""))
        raw_tokens = plain.split()
        if not raw_tokens:
            continue

        gt_tokens = [
            {
                "word": tok,
                "clean": re.sub(r"[^a-z0-9]", "", tok.lower()),
            }
            for tok in raw_tokens
        ]

        sc_whisper = [
            w for w in whisper_words
            if sc_start <= (w["start_ms"] + w["end_ms"]) // 2 < sc_end
        ]

        if not sc_whisper:
            aligned.extend(_distribute_span(gt_tokens, sc_start, sc_end))
            continue

        gt_keys = [t["clean"] for t in gt_tokens]
        wh_keys = [w["clean"] for w in sc_whisper]
        matcher = difflib.SequenceMatcher(None, gt_keys, wh_keys, autojunk=False)

        sc_aligned: list[dict[str, Any]] = []
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag == "equal":
                for k in range(i2 - i1):
                    wh = sc_whisper[j1 + k]
                    gt = gt_tokens[i1 + k]
                    sc_aligned.append(
                        {
                            "word": gt["word"],
                            "clean": gt["clean"],
                            "start_ms": wh["start_ms"],
                            "end_ms": wh["end_ms"],
                        }
                    )
            elif tag == "replace":
                seg_start = sc_whisper[j1]["start_ms"]
                seg_end = sc_whisper[j2 - 1]["end_ms"]
                sc_aligned.extend(_distribute_span(gt_tokens[i1:i2], seg_start, seg_end))
            elif tag == "delete":
                prev_ms = sc_whisper[j1 - 1]["end_ms"] if j1 > 0 else sc_start
                next_ms = sc_whisper[j1]["start_ms"] if j1 < len(sc_whisper) else sc_end
                if next_ms <= prev_ms:
                    next_ms = min(sc_end, prev_ms + 120 * (i2 - i1))
                sc_aligned.extend(_distribute_span(gt_tokens[i1:i2], prev_ms, next_ms))
            elif tag == "insert":
                continue

        for idx, item in enumerate(sc_aligned):
            item["start_ms"] = max(sc_start, min(item["start_ms"], sc_end - 40))
            if idx > 0 and item["start_ms"] < sc_aligned[idx - 1]["end_ms"]:
                item["start_ms"] = min(sc_aligned[idx - 1]["end_ms"], sc_end - 40)
            item["end_ms"] = max(item["start_ms"] + 40, min(item["end_ms"], sc_end))

        aligned.extend(sc_aligned)
    return aligned


def resolve_sfx_events(
    scene_spans: list[dict[str, Any]],
    words: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Resolve every sfx_trigger keyword to exact word.start_ms + offset_ms."""
    sfx_events: list[dict[str, Any]] = []
    for sc in scene_spans:
        sc_start = sc["start_ms"]
        sc_end = sc["end_ms"]
        sc_words = [
            w for w in words if sc_start <= (w["start_ms"] + w["end_ms"]) // 2 < sc_end
        ]
        narration_tokens = re.findall(r"[A-Za-z0-9']+", _plain_script_text(sc["narration_text"]).lower())

        for trig in sc.get("sfx_triggers", []):
            kw = str(trig["keyword"]).strip()
            kw_clean = re.sub(r"[^a-z0-9]", "", kw.lower())
            raw_sfx = str(trig["sfx_file"]).strip()
            sfx_file = LEGACY_SFX_MAP.get(raw_sfx, raw_sfx)
            if sfx_file not in {"whoosh_air.wav", "sub_thump.wav", "mech_click.wav"}:
                sfx_file = "mech_click.wav"
            offset_ms = int(trig.get("offset_ms", -80))

            matched_word = None
            for w in sc_words:
                if w["clean"] == kw_clean:
                    matched_word = w
                    break
            if matched_word is None and kw_clean:
                for w in sc_words:
                    if kw_clean in w["clean"] or (w["clean"] and w["clean"] in kw_clean):
                        matched_word = w
                        break

            if matched_word is not None:
                base_ms = matched_word["start_ms"]
            else:
                if kw.lower() in narration_tokens and len(narration_tokens) > 1:
                    ratio = narration_tokens.index(kw.lower()) / len(narration_tokens)
                else:
                    ratio = 0.15
                base_ms = int(round(sc_start + (sc_end - sc_start) * ratio))

            trigger_ms = max(0, base_ms + offset_ms)
            sfx_events.append(
                {
                    "scene_id": sc["id"],
                    "keyword": kw,
                    "sfx_file": sfx_file,
                    "offset_ms": offset_ms,
                    "word_start_ms": base_ms,
                    "trigger_ms": trigger_ms,
                    "trigger_frame": int(round((trigger_ms / 1000.0) * FPS)),
                }
            )
    sfx_events.sort(key=lambda e: e["trigger_ms"])
    return sfx_events


def build_caption_cards(
    scene_spans: list[dict[str, Any]],
    words: list[dict[str, Any]],
    total_ms: int,
) -> list[dict[str, Any]]:
    """Group Whisper timestamped words into 2-3 word kinetic caption cards."""
    cards: list[dict[str, Any]] = []
    for sc in scene_spans:
        sc_words = [
            w for w in words
            if sc["start_ms"] <= (w["start_ms"] + w["end_ms"]) // 2 < sc["end_ms"]
        ]
        if not sc_words:
            continue

        trig_kws = {
            re.sub(r"[^a-z0-9]", "", str(t["keyword"]).lower())
            for t in sc.get("sfx_triggers", [])
        }

        i = 0
        while i < len(sc_words):
            remaining = len(sc_words) - i
            if remaining == 4:
                chunk_size = 2
            elif remaining <= 3:
                chunk_size = remaining
            else:
                chunk_size = 3
                if re.search(r"[.!?,]$", sc_words[i + 1]["word"]):
                    chunk_size = 2

            chunk = sc_words[i : i + chunk_size]
            i += chunk_size

            highlight_idx = 0
            best_score = -1
            for idx, cw in enumerate(chunk):
                score = 0
                if cw["clean"] in trig_kws:
                    score += 10
                if cw["word"].isupper() and len(cw["word"]) >= 2:
                    score += 8
                if any(ch.isdigit() for ch in cw["word"]):
                    score += 6
                if cw["clean"] not in STOPWORDS:
                    score += 2 + min(len(cw["clean"]), 6) * 0.2
                if score > best_score:
                    best_score = score
                    highlight_idx = idx

            start_ms = chunk[0]["start_ms"]
            end_ms = chunk[-1]["end_ms"]
            cards.append(
                {
                    "scene_id": sc["id"],
                    "accent_color": sc["accent_color"],
                    "text": " ".join(w["word"] for w in chunk),
                    "highlight_index": highlight_idx,
                    "highlight_word": chunk[highlight_idx]["word"],
                    "crimson_word": chunk[highlight_idx]["word"],
                    "start_ms": start_ms,
                    "end_ms": end_ms,
                    "start_frame": int(round((start_ms / 1000.0) * FPS)),
                    "end_frame": max(
                        int(round((start_ms / 1000.0) * FPS)) + 1,
                        int(round((end_ms / 1000.0) * FPS)),
                    ),
                    "words": [
                        {
                            "word": w["word"],
                            "start_ms": w["start_ms"],
                            "end_ms": w["end_ms"],
                        }
                        for w in chunk
                    ],
                }
            )

    for idx in range(len(cards) - 1):
        if cards[idx]["end_ms"] > cards[idx + 1]["start_ms"]:
            cards[idx]["end_ms"] = cards[idx + 1]["start_ms"]
            cards[idx]["end_frame"] = max(
                cards[idx]["start_frame"] + 1,
                cards[idx + 1]["start_frame"],
            )
    if cards and cards[-1]["end_ms"] > total_ms:
        cards[-1]["end_ms"] = total_ms
        cards[-1]["end_frame"] = int(round((total_ms / 1000.0) * FPS))
    return cards


def build_vocal_chain_filter() -> str:
    """Warm studio broadcast vocal mastering chain."""
    return (
        "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
        "highpass=f=65,"
        "equalizer=f=180:width_type=o:width=1.2:g=2.5,"
        "equalizer=f=6500:width_type=o:width=1.0:g=-3.0,"
        "acompressor=threshold=-18dB:ratio=2.5:attack=15:release=120"
    )


def mix_and_master_audio(
    speech_wav: Path,
    sfx_events: list[dict[str, Any]],
    total_ms: int,
    tmp_dir: Path,
) -> Path:
    """
    Apply warm broadcast vocal chain, mix textured SFX + -22 dB rhythmic
    tech_pulse_bed.wav, and master via two-pass FFmpeg loudnorm to -14 LUFS / -1.0 dBTP.
    """
    ensure_procedural_sfx()
    bed_wav = SFX_DIR / "tech_pulse_bed.wav"
    total_sec = max(1.0, total_ms / 1000.0)
    fade_out_st = max(0.0, total_sec - 0.45)

    mixed_raw = tmp_dir / "mixed_raw.wav"
    inputs: list[str] = [
        "-i",
        str(speech_wav),
        "-stream_loop",
        "-1",
        "-i",
        str(bed_wav),
    ]
    filter_parts: list[str] = [
        f"[0:a]{build_vocal_chain_filter()}[voice]",
        (
            f"[1:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"atrim=0:{total_sec:.4f},asetpts=PTS-STARTPTS,"
            f"afade=t=in:st=0:d=0.25,afade=t=out:st={fade_out_st:.4f}:d=0.45,"
            f"volume=-22dB[bed]"
        ),
    ]

    mix_labels = ["[voice]", "[bed]"]
    for idx, ev in enumerate(sfx_events):
        sfx_path = SFX_DIR / ev["sfx_file"]
        if not sfx_path.exists():
            continue
        input_idx = 2 + idx
        inputs.extend(["-i", str(sfx_path)])
        delay = max(0, int(ev["trigger_ms"]))
        lbl = f"[sfx{idx}]"
        sfx_vol = "-6dB" if ev["sfx_file"] == "sub_thump.wav" else "-8dB"
        filter_parts.append(
            f"[{input_idx}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"volume={sfx_vol},adelay={delay}|{delay}{lbl}"
        )
        mix_labels.append(lbl)

    filter_parts.append(
        f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=0:normalize=0,"
        f"atrim=0:{total_sec:.4f}[mixed]"
    )

    _run(
        [
            "ffmpeg",
            "-y",
            *inputs,
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "[mixed]",
            "-ar",
            str(SAMPLE_RATE),
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(mixed_raw),
        ]
    )

    # Pass 1: measure loudnorm stats (TP=-2.2 leaves AAC headroom so MP4 true peak <= -1.0 dBFS)
    pass1 = _run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(mixed_raw),
            "-af",
            "loudnorm=I=-14:TP=-2.2:LRA=7:print_format=json",
            "-f",
            "null",
            "-",
        ]
    )
    json_match = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", pass1.stderr, re.DOTALL)
    if not json_match:
        raise RuntimeError(f"Failed to parse loudnorm pass 1 JSON from FFmpeg:\n{pass1.stderr}")
    stats = json.loads(json_match.group(0))

    # Pass 2: apply exact mastering to -14 LUFS / <= -1.0 dBTP (after AAC encoding)
    loudnorm_filter = (
        f"loudnorm=I=-14:TP=-2.2:LRA=7:"
        f"measured_I={stats['input_i']}:"
        f"measured_TP={stats['input_tp']}:"
        f"measured_LRA={stats['input_lra']}:"
        f"measured_thresh={stats['input_thresh']}:"
        f"offset={stats['target_offset']}:"
        f"linear=true:print_format=summary"
    )
    _run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(mixed_raw),
            "-af",
            loudnorm_filter,
            "-ar",
            str(SAMPLE_RATE),
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(MASTER_AUDIO_PATH),
        ]
    )
    return MASTER_AUDIO_PATH


def measure_ebur128(audio_path: Path) -> tuple[float, float]:
    proc = _run(
        [
            "ffmpeg",
            "-nostats",
            "-i",
            str(audio_path),
            "-af",
            "ebur128=peak=true",
            "-f",
            "null",
            "-",
        ]
    )
    i_match = re.findall(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", proc.stderr)
    tp_match = re.findall(r"Peak:\s*(-?\d+(?:\.\d+)?)\s*dBFS", proc.stderr)
    lufs = float(i_match[-1]) if i_match else -99.0
    tp = float(tp_match[-1]) if tp_match else 0.0
    return lufs, tp


def main() -> int:
    if not DIRECTOR_PATH.exists():
        print(f"FATAL: Missing {DIRECTOR_PATH}. Run pipeline/scout_and_direct.py first.", file=sys.stderr)
        return 1

    sheet = json.loads(DIRECTOR_PATH.read_text(encoding="utf-8"))
    scenes = sheet["scenes"]
    tmp_dir = WORK_DIR / "audio_tmp"

    print("[voice_and_align] Ensuring textured SFX WAVs in assets/sfx/ (no ding.wav)...")
    ensure_procedural_sfx()

    print("[voice_and_align] Synthesizing continuous TTS via 3-tier CPU waterfall (chatterbox-tts -> pocket-tts -> kokoro-onnx) + silenceremove (>0.45s) + 250ms pad...")
    speech_wav, scene_spans, used_voice = synthesize_and_clean_scenes(scenes, tmp_dir)
    total_ms = _wav_duration_ms(speech_wav)
    total_frames = max(1, int(round((total_ms / 1000.0) * FPS)))
    print(f"  Voice used: {used_voice} | Clean speech duration: {total_ms}ms ({total_frames} frames)")

    print("[voice_and_align] Running faster-whisper (tiny.en CPU) for millisecond word alignment...")
    initial_prompt = " ".join(_plain_script_text(sc.get("narration_text", "")) for sc in scenes)
    raw_words = transcribe_words_ms(speech_wav, initial_prompt=initial_prompt)
    words = align_words_to_script(scene_spans, raw_words)
    print(f"  Whisper detected {len(raw_words)} words -> script-aligned {len(words)} spoken words.")

    sfx_events = resolve_sfx_events(scene_spans, words)
    caption_cards = build_caption_cards(scene_spans, words, total_ms)

    print("[voice_and_align] Mixing warm vocal EQ + textured SFX + -22 dB tech_pulse_bed -> -14 LUFS / -1 dBTP...")
    mix_and_master_audio(speech_wav, sfx_events, total_ms, tmp_dir)
    lufs, tp = measure_ebur128(MASTER_AUDIO_PATH)
    print(f"  Mastered audio EBU R128: Integrated={lufs:.2f} LUFS, TruePeak={tp:.2f} dBFS")

    timeline = {
        "fps": FPS,
        "width": WIDTH,
        "height": HEIGHT,
        "total_duration_ms": total_ms,
        "total_frames": total_frames,
        "voice": used_voice,
        "audio_lufs": round(lufs, 2),
        "audio_true_peak_db": round(tp, 2),
        "title": sheet["title"],
        "cover_headline": sheet["cover_headline"],
        "pinned_comment": sheet["pinned_comment"],
        "platform_copy": sheet.get("platform_copy"),
        "audio_path": "work/master_audio.wav",
        "scenes": [
            {
                "id": sc["id"],
                "is_rehook": sc["is_rehook"],
                "loop_node": sc.get("loop_node"),
                "visual_archetype": sc.get("visual_archetype"),
                "visual_payload": sc.get("visual_payload"),
                "repo_name": sc["repo_name"],
                "stars": sc["stars"],
                "license": sc.get("license", "Open Source"),
                "tagline": sc["tagline"],
                "accent_color": sc["accent_color"],
                "terminal_cmd": sc.get("terminal_cmd", ""),
                "flow_nodes": sc.get("flow_nodes", ["Input", "AI Core", "Output"]),
                "shot_direction": sc.get(
                    "shot_direction",
                    {
                        "camera_move": "snap_push",
                        "entry_physics": "anticipation_overshoot",
                        "surface_mood": "apple_light",
                        "focal_target": "header",
                        "transition_in": "flash_cut",
                    },
                ),
                "start_ms": sc["start_ms"],
                "end_ms": sc["end_ms"],
                "start_frame": sc["start_frame"],
                "end_frame": sc["end_frame"],
            }
            for sc in scene_spans
        ],
        "caption_cards": caption_cards,
        "sfx_events": sfx_events,
    }

    TIMELINE_PATH.write_text(json.dumps(timeline, indent=2), encoding="utf-8")
    PUBLIC_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(TIMELINE_PATH, PUBLIC_DIR / "timeline.json")
    shutil.copy2(MASTER_AUDIO_PATH, PUBLIC_DIR / "master_audio.wav")
    print(f"[voice_and_align] Wrote {TIMELINE_PATH} and synced to public/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

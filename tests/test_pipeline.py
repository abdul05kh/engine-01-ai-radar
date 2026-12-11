"""Unit & contract tests for engine-01-ai-radar pipeline."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import wave
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "pipeline"))

import publish_instagram  # noqa: E402
import publish_youtube  # noqa: E402
import scout_and_direct  # noqa: E402
import voice_and_align  # noqa: E402


def test_title_sanitization_bounds_and_no_ellipsis() -> None:
    cases = [
        "",
        "...",
        "AI",
        "Short",
        "AI Tools...",
        "This is a very long YouTube Shorts title that keeps going on and on forever without stopping...",
        "3 Free AI GitHub Repos Replacing Paid Dev Tools",
    ]
    for raw in cases:
        t = scout_and_direct.sanitize_title(raw)
        assert t == t.strip(), f"Title '{t}' has leading/trailing whitespace"
        assert 45 <= len(t) <= 58, f"Title '{t}' len={len(t)} out of bounds"
        assert "..." not in t
        assert "…" not in t


def test_strip_banned_starters() -> None:
    assert scout_and_direct.strip_banned_starters("Yeah, stop paying for tools. Okay, watch this.") == (
        "Stop paying for tools. Watch this."
    )
    assert scout_and_direct.strip_banned_starters("So basically, try this repo.") == "Try this repo."
    assert scout_and_direct.strip_banned_starters("So. Check this out.") == "Check this out."
    assert scout_and_direct.strip_banned_starters("Yeah—stop paying now.") == "Stop paying now."
    assert scout_and_direct.strip_banned_starters("[sigh] Yeah, stop paying monthly.") == "[sigh] Stop paying monthly."
    assert scout_and_direct.strip_banned_starters("[chuckle] stop right here.") == "[chuckle] Stop right here."


def test_normalize_sfx_triggers_and_sheet_normalization() -> None:
    triggers = scout_and_direct.normalize_sfx_triggers(
        [{"keyword": "Stop", "sfx_file": "ding.wav", "offset_ms": -80}],
        '<break time="160ms"/> Stop paying monthly.',
        default_sfx="sub_thump.wav",
    )
    assert triggers[0]["keyword"] == "Stop"
    assert triggers[0]["sfx_file"] in scout_and_direct.VALID_SFX_FILES
    assert triggers[0]["sfx_file"] != "ding.wav"

    sheet = scout_and_direct.validate_and_normalize_sheet(
        {
            "title": "3 Free AI GitHub Repos Replacing Paid Dev Tools",
            "scenes": [
                {
                    "narration_text": "Stop paying monthly for basic AI tools.",
                    "stars": "1,421",
                    "is_rehook": "false",
                }
            ]
            * 5,
        },
        repos=[{"repo_name": "a/b", "stars": 10, "tagline": "t", "license": "MIT"}] * 3,
        source_mode="test",
    )
    assert sheet["scenes"][0]["stars"] == 1421
    assert sheet["scenes"][0]["is_rehook"] is False
    assert [s["visual_archetype"] for s in sheet["scenes"]] == list(scout_and_direct.VISUAL_ARCHETYPES)
    for sc in sheet["scenes"]:
        assert isinstance(sc["visual_payload"], dict)
        assert sc["visual_payload"]["kind"] == sc["visual_archetype"]


def test_score_repo_filters_non_ai_and_awesome_lists() -> None:
    _, ok_non_ai = scout_and_direct._score_repo(
        {
            "full_name": "user/cat-wallpapers",
            "description": "Download cute cat wallpapers for your desktop.",
            "language": "Python",
            "stargazers_count": 500,
        }
    )
    assert not ok_non_ai

    _, ok_awesome = scout_and_direct._score_repo(
        {
            "full_name": "user/awesome-ai-links",
            "description": "Curated list of AI agent links and resources.",
            "language": "Python",
            "stargazers_count": 900,
        }
    )
    assert not ok_awesome

    score_ok, ok_real = scout_and_direct._score_repo(
        {
            "full_name": "user/fast-mcp-agent",
            "description": "Local MCP inference engine and CLI assistant for coding workflows.",
            "language": "Python",
            "license": {"spdx_id": "MIT"},
            "stargazers_count": 420,
        }
    )
    assert ok_real and score_ok > 0


def test_align_words_to_script_fixes_whisper_typos() -> None:
    scenes = [
        {
            "id": "scene_2",
            "start_ms": 0,
            "end_ms": 4000,
            "narration_text": "Look at zword: local reverse engineering, zero lock-in.",
        }
    ]
    whisper_words = [
        {"word": "Look", "clean": "look", "start_ms": 100, "end_ms": 260},
        {"word": "at", "clean": "at", "start_ms": 270, "end_ms": 380},
        {"word": "is", "clean": "is", "start_ms": 400, "end_ms": 500},
        {"word": "Word", "clean": "word", "start_ms": 510, "end_ms": 800},
        {"word": "local", "clean": "local", "start_ms": 850, "end_ms": 1100},
        {"word": "reverse", "clean": "reverse", "start_ms": 1120, "end_ms": 1500},
        {"word": "engineering,", "clean": "engineering", "start_ms": 1520, "end_ms": 2000},
        {"word": "zero", "clean": "zero", "start_ms": 2100, "end_ms": 2400},
        {"word": "lock", "clean": "lock", "start_ms": 2420, "end_ms": 2700},
        {"word": "-in.", "clean": "in", "start_ms": 2710, "end_ms": 3000},
    ]
    aligned = voice_and_align.align_words_to_script(scenes, whisper_words)
    tokens = [w["word"] for w in aligned]
    assert tokens == ["Look", "at", "zword:", "local", "reverse", "engineering,", "zero", "lock-in."]
    assert aligned[2]["start_ms"] == 400
    assert aligned[2]["end_ms"] == 800
    assert aligned[-1]["start_ms"] == 2420
    assert aligned[-1]["end_ms"] == 3000
    for idx in range(1, len(aligned)):
        assert aligned[idx]["start_ms"] >= aligned[idx - 1]["end_ms"]


def test_ci_without_gemini_key_fails_loudly() -> None:
    env = os.environ.copy()
    env["CI"] = "true"
    env.pop("GEMINI_API_KEY", None)
    proc = subprocess.run(
        [sys.executable, str(ROOT_DIR / "pipeline" / "scout_and_direct.py")],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert proc.returncode == 1
    assert "GEMINI_API_KEY" in proc.stderr


def test_continuous_narration_cleaning_and_vocal_chain() -> None:
    cleaned = voice_and_align.clean_narration_for_tts(
        'Stop scrolling.<break time="200ms"/> Check this repo.<break time="0.3s"/> Done.'
    )
    assert "<break" not in cleaned
    assert cleaned == "Stop scrolling. Check this repo. Done."

    chain = voice_and_align.build_vocal_chain_filter()
    assert "highpass=f=65" in chain
    assert "equalizer=f=180:width_type=o:width=1.2:g=2.5" in chain
    assert "equalizer=f=6500:width_type=o:width=1.0:g=-3.0" in chain
    assert "acompressor=threshold=-18dB:ratio=2.5:attack=15:release=120" in chain


def test_sfx_assets_textured_and_no_ding_wav() -> None:
    voice_and_align.ensure_procedural_sfx()
    sfx_dir = ROOT_DIR / "assets" / "sfx"
    for banned in ("ding.wav", "pop.wav", "whoosh.wav", "boom.wav", "tick.wav"):
        assert not (sfx_dir / banned).exists(), f"Obsolete tonal SFX still exists: {banned}"

    for name in ("whoosh_air.wav", "sub_thump.wav", "mech_click.wav", "tech_pulse_bed.wav"):
        wav_path = sfx_dir / name
        assert wav_path.exists()
        with wave.open(str(wav_path), "rb") as wf:
            assert wf.getnchannels() == 2
            assert wf.getframerate() == 48000
            assert wf.getnframes() > 100


def test_resolve_sfx_events_j_cut_prelap() -> None:
    scenes = [
        {
            "id": "scene_1",
            "start_ms": 0,
            "end_ms": 5000,
            "narration_text": "Stop paying monthly for basic AI tools.",
            "sfx_triggers": [
                {"keyword": "Stop", "sfx_file": "sub_thump.wav", "offset_ms": -80},
                {"keyword": "monthly", "sfx_file": "whoosh_air.wav", "offset_ms": -80},
            ],
        }
    ]
    words = [
        {"word": "Stop", "clean": "stop", "start_ms": 120, "end_ms": 380},
        {"word": "paying", "clean": "paying", "start_ms": 390, "end_ms": 700},
        {"word": "monthly", "clean": "monthly", "start_ms": 710, "end_ms": 1100},
    ]
    events = voice_and_align.resolve_sfx_events(scenes, words)
    assert len(events) == 2
    assert events[0]["trigger_ms"] == 40
    assert events[0]["sfx_file"] == "sub_thump.wav"
    assert events[1]["trigger_ms"] == 630
    assert events[1]["sfx_file"] == "whoosh_air.wav"


def test_strip_banned_list_transitions() -> None:
    assert scout_and_direct.strip_banned_starters("First up, meshmuse: fast bridge.") == (
        "Meshmuse: fast bridge."
    )
    assert scout_and_direct.strip_banned_starters("Next, zword: local engine.") == (
        "Zword: local engine."
    )
    assert scout_and_direct.strip_banned_starters("Finally, nanolize: shrink repos.") == (
        "Nanolize: shrink repos."
    )


def test_shot_direction_and_archetypes_enforcement() -> None:
    repos = [
        {"repo_name": "a/alpha", "short_name": "alpha", "stars": 100, "tagline": "Alpha tool", "language": "Python", "license": "MIT"},
        {"repo_name": "b/beta", "short_name": "beta", "stars": 200, "tagline": "Beta tool", "language": "Rust", "license": "MIT"},
        {"repo_name": "c/gamma", "short_name": "gamma", "stars": 300, "tagline": "Gamma tool", "language": "Go", "license": "Apache-2.0"},
    ]
    raw = {
        "title": "3 Free AI GitHub Repos Replacing Paid Dev Tools",
        "scenes": [
            {
                "narration_text": "Stop paying for tools.",
                "is_rehook": True,
                "shot_direction": {
                    "camera_move": "snap_push",
                    "entry_physics": "anticipation_overshoot",
                    "surface_mood": "apple_light",
                    "focal_target": "header",
                    "transition_in": "flash_cut",
                },
            },
            {
                "narration_text": "Most devs miss alpha.",
                "is_rehook": True,
                "shot_direction": {
                    "camera_move": "snap_push",
                    "entry_physics": "whip_smear",
                    "surface_mood": "apple_light",
                    "focal_target": "terminal",
                    "transition_in": "whip_cut",
                },
            },
            {
                "narration_text": "Wait until you see beta.",
                "is_rehook": True,
                "shot_direction": {
                    "camera_move": "whip_left",
                    "entry_physics": "anticipation_overshoot",
                    "surface_mood": "apple_light",
                    "focal_target": "flow_nodes",
                    "transition_in": "zoom_through",
                },
            },
            {
                "narration_text": "Check out gamma right now.",
                "is_rehook": True,
                "shot_direction": {
                    "camera_move": "whip_left",
                    "entry_physics": "slam_settle",
                    "surface_mood": "apple_light",
                    "focal_target": "terminal",
                    "transition_in": "flash_cut",
                },
            },
            {
                "narration_text": "Comment REPO below.",
                "is_rehook": False,
                "shot_direction": {
                    "camera_move": "impact_shake",
                    "entry_physics": "whip_smear",
                    "surface_mood": "terminal_dark",
                    "focal_target": "header",
                    "transition_in": "zoom_through",
                },
            },
        ],
    }
    sheet = scout_and_direct.validate_and_normalize_sheet(raw, repos=repos, source_mode="test")
    scenes = sheet["scenes"]
    assert [sc["visual_archetype"] for sc in scenes] == [
        "kinetic_hook",
        "isometric_demo",
        "benchmark_race",
        "node_collapse",
        "dm_mockup_cta",
    ]
    for idx, sc in enumerate(scenes):
        sd = sc["shot_direction"]
        assert sd["camera_move"] in scout_and_direct.CAMERA_MOVES
        assert sd["entry_physics"] in scout_and_direct.ENTRY_PHYSICS
        assert sd["surface_mood"] in scout_and_direct.SURFACE_MOODS
        assert sd["focal_target"] in scout_and_direct.FOCAL_TARGETS
        assert sd["transition_in"] in scout_and_direct.TRANSITIONS_IN
        assert isinstance(sc["terminal_cmd"], str) and len(sc["terminal_cmd"]) > 0
        assert isinstance(sc["flow_nodes"], list) and len(sc["flow_nodes"]) == 3
        assert sc["visual_payload"]["kind"] == sc["visual_archetype"]
        for trig in sc["sfx_triggers"]:
            assert trig["sfx_file"] in scout_and_direct.VALID_SFX_FILES
        if idx > 0:
            assert sd["camera_move"] != scenes[idx - 1]["shot_direction"]["camera_move"]

    assert scenes[1]["shot_direction"]["surface_mood"] == "spotlight_invert"
    assert scenes[3]["shot_direction"]["surface_mood"] == "spotlight_invert"
    assert scenes[4]["shot_direction"]["focal_target"] == "cta"
    assert scenes[4]["shot_direction"]["entry_physics"] == "slam_settle"
    assert scenes[4]["visual_payload"]["dm_repo_list"] == ["a/alpha", "b/beta", "c/gamma"]


def test_deterministic_sheet_no_stuttered_names_or_lazy_transitions() -> None:
    repos = [
        {
            "repo_name": "liebridunin1973/meshmuse",
            "short_name": "meshmuse",
            "stars": 1421,
            "tagline": "AI assistant and MCP bridge for Blender chat",
            "description": "AI assistant and MCP bridge for Blender chat",
            "language": "Python",
            "license": "MIT",
        },
        {
            "repo_name": "sai2fast/zword",
            "short_name": "zword",
            "stars": 1966,
            "tagline": "The reverse engineering engine built for AI agents",
            "description": "The reverse engineering engine built for AI agents",
            "language": "Rust",
            "license": "Apache-2.0",
        },
        {
            "repo_name": "NVlabs/nanolize",
            "short_name": "nanolize",
            "stars": 751,
            "tagline": "Nanolize any repository into a nano one",
            "description": "Nanolize any repository into a nano one",
            "language": "Python",
            "license": "Apache-2.0",
        },
    ]
    sheet = scout_and_direct.build_deterministic_director_sheet(repos)
    assert len({sc["visual_archetype"] for sc in sheet["scenes"]}) == 5
    for idx, sc in enumerate(sheet["scenes"]):
        narr = sc["narration_text"].lower()
        assert "<break" not in narr
        assert not narr.startswith(("first up", "next", "finally"))
        assert "nanolize: nanolize" not in narr
        assert len(sc["flow_nodes"]) == 3
        assert sc["terminal_cmd"]
        assert sc["visual_payload"]["kind"] == sc["visual_archetype"]
        if idx > 0:
            assert sc["shot_direction"]["camera_move"] != sheet["scenes"][idx - 1]["shot_direction"]["camera_move"]


def test_adversarial_stutter_transitions_and_malformed_shot_direction() -> None:
    assert (
        scout_and_direct.strip_banned_starters('<break time="160ms"/> First up, meshmuse. Check this — next, zword.')
        == "Meshmuse. Check this — zword."
    )
    assert (
        scout_and_direct._avoid_stuttered_repo_intro("browser use", "Browser-use makes websites accessible")
        == "Browser-use makes websites accessible"
    )

    repos = [
        {
            "repo_name": "browser-use/extremely-long-repository-name-over-forty-chars",
            "short_name": "extremely long repository name over forty chars",
            "stars": 52400,
            "tagline": "Make websites accessible for AI agents",
            "language": "Python",
            "license": "MIT",
        },
        {
            "repo_name": "astral-sh/uv",
            "short_name": "uv",
            "stars": 44800,
            "tagline": "Extremely fast Python package manager",
            "language": "Rust",
            "license": "MIT",
        },
        {
            "repo_name": "browser-use/browser-use",
            "short_name": "browser use",
            "stars": 12000,
            "tagline": "Browser-use controls real browsers",
            "language": "Python",
            "license": "MIT",
        },
    ]
    raw = {
        "title": "3 Free AI Tools",
        "scenes": [
            {
                "narration_text": "Stop paying monthly.",
                "shot_direction": "invalid-string",
                "terminal_cmd": "echo 'very long command that definitely exceeds forty eight characters total'\n&& ls",
                "flow_nodes": ["only-one"],
                "visual_payload": {"kinetic_words": ["PAY", "ZERO"], "shatter_pills": ["a"]},
            },
            {
                "repo_name": "astral-sh/uv",
                "narration_text": "uv: uv is an extremely fast Python manager.",
                "shot_direction": {"camera_move": "bogus", "surface_mood": "unknown"},
                "visual_payload": "invalid",
            },
            {
                "repo_name": "browser-use/browser-use",
                "narration_text": "browser use: Browser-use controls browsers.",
                "shot_direction": None,
                "visual_payload": {"baseline_pct": 999},
            },
            {
                "narration_text": "Final drop.",
                "shot_direction": {"camera_move": "dolly_pull"},
                "visual_payload": {"orbit_labels": ["a.py", "b.py"]},
            },
            {
                "narration_text": "Grab links now.",
                "shot_direction": {"camera_move": "dolly_pull"},
            },
        ],
    }
    sheet = scout_and_direct.validate_and_normalize_sheet(raw, repos=repos, source_mode="adversarial")
    assert len(sheet["scenes"][0]["terminal_cmd"]) <= 48
    assert "\n" not in sheet["scenes"][0]["terminal_cmd"]
    assert len(sheet["scenes"][0]["flow_nodes"]) == 3
    assert len(sheet["scenes"][0]["visual_payload"]["shatter_pills"]) == 3
    assert sheet["scenes"][2]["visual_payload"]["baseline_pct"] <= 48
    assert len(sheet["scenes"][3]["visual_payload"]["orbit_labels"]) == 18
    assert "uv: uv" not in sheet["scenes"][1]["narration_text"].lower()
    assert "browser use: browser-use" not in sheet["scenes"][2]["narration_text"].lower()
    for idx, sc in enumerate(sheet["scenes"]):
        assert sc["shot_direction"]["camera_move"] in scout_and_direct.CAMERA_MOVES
        if idx > 0:
            assert sc["shot_direction"]["camera_move"] != sheet["scenes"][idx - 1]["shot_direction"]["camera_move"]


def test_visual_payload_placeholder_rejection_and_domain_adaptation() -> None:
    repos = [
        {
            "repo_name": "browser-use/browser-use",
            "short_name": "browser use",
            "stars": 52400,
            "tagline": "Make websites accessible for AI agents",
            "description": "Make websites accessible for AI agents",
            "language": "Python",
            "license": "MIT",
        },
        {
            "repo_name": "astral-sh/uv",
            "short_name": "uv",
            "stars": 44800,
            "tagline": "Extremely fast Python package manager",
            "description": "Extremely fast Python package and project manager",
            "language": "Rust",
            "license": "MIT",
        },
        {
            "repo_name": "ollama/ollama",
            "short_name": "ollama",
            "stars": 128000,
            "tagline": "Run local open-weight AI models in seconds",
            "description": "Get up and running with local large language models",
            "language": "Go",
            "license": "MIT",
        },
    ]
    raw = {
        "title": "3 Free AI GitHub Repos Replacing Paid Dev Tools",
        "scenes": [
            {
                "narration_text": "Stop paying monthly.",
                "visual_payload": {"kinetic_words": ["WORD1", "WORD2", "WORD3"]},
            },
            {"narration_text": "Check browser use."},
            {
                "narration_text": "Check uv.",
                "visual_payload": {"repo_label": "owner/repo"},
            },
            {
                "narration_text": "Check ollama.",
                "visual_payload": {"core_label": "REPO"},
            },
            {
                "narration_text": "Comment REPO below.",
                "visual_payload": {"dm_repo_list": ["repo1", "repo2", "repo3"]},
            },
        ],
    }
    sheet = scout_and_direct.validate_and_normalize_sheet(raw, repos=repos, source_mode="test")
    assert sheet["scenes"][0]["visual_payload"]["kinetic_words"] == ["STOP", "PAYING", "MONTHLY"]
    assert sheet["scenes"][2]["visual_payload"]["repo_label"] == "astral-sh/uv"
    # Non-compression Go/LLM repo ollama must NOT hardcode 142 MB -> 1.8 MB compression copy
    nc = sheet["scenes"][3]["visual_payload"]
    assert nc["core_label"] == "OLLAMA"
    assert nc["stage_title"] == "LOCAL MODEL CONSOLIDATION"
    assert nc["unit"] != "MB"
    assert all(lbl.endswith(".go") for lbl in nc["orbit_labels"])
    assert sheet["scenes"][4]["visual_payload"]["dm_repo_list"] == [
        "browser-use/browser-use",
        "astral-sh/uv",
        "ollama/ollama",
    ]


def test_spoken_stars_formatting_loop_nodes_and_platform_copy() -> None:
    assert scout_and_direct.format_spoken_stars(781) == "781"
    assert scout_and_direct.format_spoken_stars(1423) == "1.4K"
    assert scout_and_direct.format_spoken_stars(52400) == "52.4K"
    assert scout_and_direct.format_spoken_stars(128000) == "128K"
    assert scout_and_direct.format_spoken_stars(1_500_000) == "1.5M"

    repos = [
        {"repo_name": "a/alpha", "short_name": "alpha", "stars": 1423, "tagline": "Alpha AI tool", "language": "Python", "license": "MIT"},
        {"repo_name": "b/beta", "short_name": "beta", "stars": 52400, "tagline": "Beta fast tool", "language": "Rust", "license": "MIT"},
        {"repo_name": "c/gamma", "short_name": "gamma", "stars": 781, "tagline": "Gamma nano tool", "language": "Go", "license": "Apache-2.0"},
    ]
    sheet = scout_and_direct.build_deterministic_director_sheet(repos)
    assert [sc["loop_node"] for sc in sheet["scenes"]] == ["HOOK", "REPO 01", "REPO 02", "REPO 03", "UNLOCK"]

    # Spoken star counts >= 1000 use natural K-format while HUD stars remain exact integers
    assert "1.4K" in sheet["scenes"][1]["narration_text"]
    assert "1423" not in sheet["scenes"][1]["narration_text"]
    assert sheet["scenes"][1]["stars"] == 1423
    assert "52.4K" in sheet["scenes"][2]["narration_text"]
    assert sheet["scenes"][2]["stars"] == 52400
    assert "781" in sheet["scenes"][3]["narration_text"]
    assert sheet["scenes"][3]["stars"] == 781

    # platform_copy + backward-compatible top-level title / pinned_comment
    pc = sheet["platform_copy"]
    assert set(pc.keys()) == {
        "yt_title",
        "yt_description",
        "yt_tags",
        "yt_pinned_comment",
        "ig_caption",
        "encore_alt_caption",
    }
    assert 45 <= len(pc["yt_title"]) <= 58
    assert "#Shorts" in pc["yt_description"]
    for r in repos:
        expected_url = f"https://github.com/{r['repo_name']}"
        assert r["repo_name"] in pc["yt_description"]
        assert expected_url in pc["yt_description"]
        assert expected_url in pc["yt_pinned_comment"]
    assert 12 <= len(pc["yt_tags"]) <= 15
    assert len(",".join(pc["yt_tags"])) < 450
    assert "Comment REPO" not in pc["yt_pinned_comment"]
    assert "Comment REPO" in pc["ig_caption"]
    assert len(re.findall(r"#\w+", pc["ig_caption"])) == 5
    assert "Comment REPO" in pc["encore_alt_caption"]
    assert sheet["title"] == pc["yt_title"]
    assert sheet["pinned_comment"] == pc["yt_pinned_comment"]

    # Spoken narration uses lowercase "repo" while visual_payload/CTA keep uppercase "REPO"
    assert "comment repo" in sheet["scenes"][4]["narration_text"].lower()
    assert "REPO" not in sheet["scenes"][4]["narration_text"]
    assert sheet["scenes"][4]["visual_payload"]["comment_keyword"] == "REPO"


def test_expression_tags_stripped_before_caption_alignment_and_crimson_word() -> None:
    raw = "[sigh] Stop paying monthly [chuckle] for basic tools."
    assert "[sigh]" in voice_and_align.clean_narration_for_tts(raw, preserve_expression_tags=True)
    assert "[sigh]" not in voice_and_align.clean_narration_for_tts(raw, preserve_expression_tags=False)
    assert "[chuckle]" not in voice_and_align.clean_narration_for_tts(raw, preserve_expression_tags=False)

    scenes = [
        {
            "id": "scene_1",
            "accent_color": "#2563EB",
            "start_ms": 0,
            "end_ms": 3000,
            "narration_text": "[sigh] Stop paying [chuckle] monthly now.",
            "sfx_triggers": [{"keyword": "Stop", "sfx_file": "sub_thump.wav", "offset_ms": -80}],
        }
    ]
    whisper_words = [
        {"word": "Stop", "clean": "stop", "start_ms": 120, "end_ms": 400},
        {"word": "paying", "clean": "paying", "start_ms": 410, "end_ms": 800},
        {"word": "monthly", "clean": "monthly", "start_ms": 810, "end_ms": 1300},
        {"word": "now.", "clean": "now", "start_ms": 1310, "end_ms": 1700},
    ]
    aligned = voice_and_align.align_words_to_script(scenes, whisper_words)
    tokens = [w["word"] for w in aligned]
    assert tokens == ["Stop", "paying", "monthly", "now."]
    assert all("[" not in tok and "]" not in tok for tok in tokens)

    cards = voice_and_align.build_caption_cards(scenes, aligned, total_ms=3000)
    assert len(cards) >= 1
    for card in cards:
        assert "crimson_word" in card and card["crimson_word"] == card["highlight_word"]
        assert "[" not in card["text"] and "]" not in card["text"]


def test_tts_waterfall_fallback_order_and_trailing_pad(monkeypatch: pytest.MonkeyPatch) -> None:
    assert voice_and_align.TRAILING_PAD_MS == 250

    wf = voice_and_align._HumanizedTTSWaterfall(forced_tier="auto")
    calls: list[str] = []

    def fail_t1() -> bool:
        calls.append("tier1")
        return False

    def fail_t2() -> bool:
        calls.append("tier2")
        return False

    def ok_t3() -> bool:
        calls.append("tier3")
        wf.tier_name = "kokoro-onnx"
        wf.voice_label = "kokoro-onnx:af_heart(0.40)+am_adam(0.60)"
        return True

    monkeypatch.setattr(wf, "_init_tier1_chatterbox", fail_t1)
    monkeypatch.setattr(wf, "_init_tier2_pocket", fail_t2)
    monkeypatch.setattr(wf, "_init_tier3_kokoro", ok_t3)

    tier = wf.ensure_initialized()
    assert tier == "kokoro-onnx"
    assert calls == ["tier1", "tier2", "tier3"]


def test_publish_youtube_uses_platform_copy_and_handles_403_thumbnail(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from googleapiclient.errors import HttpError

    timeline_file = tmp_path / "timeline.json"
    timeline_file.write_text(
        json.dumps(
            {
                "title": "Fallback Title",
                "pinned_comment": "Fallback Comment",
                "platform_copy": {
                    "yt_title": "3 Free AI GitHub Repos Replacing Paid Dev Tools",
                    "yt_description": "Sentence one. Sentence two with a/alpha, b/beta, c/gamma. Comment REPO! #Shorts",
                    "yt_tags": ["AI", "GitHub", "Shorts", "Open Source"],
                    "yt_pinned_comment": "Pinned repos here. Comment REPO!",
                },
            }
        ),
        encoding="utf-8",
    )
    video_file = tmp_path / "daily_short.mp4"
    video_file.write_bytes(b"fake-mp4")
    cover_file = tmp_path / "cover.png"
    cover_file.write_bytes(b"fake-png")

    captured: dict[str, object] = {}

    class _FakeInsertReq:
        def next_chunk(self):
            return (None, {"id": "vid_123"})

    class _FakeThumbReq:
        def execute(self):
            raise HttpError(SimpleNamespace(status=403, reason="Forbidden"), b"phone verification required")

    class _FakeCommentReq:
        def execute(self):
            return {"id": "cmt_456"}

    class _FakeYoutube:
        def videos(self):
            class _V:
                def insert(self, part, body, media_body):
                    captured["video_insert_body"] = body
                    return _FakeInsertReq()

            return _V()

        def thumbnails(self):
            class _T:
                def set(self, videoId, media_body):
                    captured["thumb_video_id"] = videoId
                    captured["thumb_media_body"] = media_body
                    return _FakeThumbReq()

            return _T()

        def commentThreads(self):
            class _C:
                def insert(self, part, body):
                    captured["comment_body"] = body
                    return _FakeCommentReq()

            return _C()

    monkeypatch.setattr(publish_youtube, "TIMELINE_PATH", timeline_file)
    monkeypatch.setattr(publish_youtube, "_build_credentials", lambda: object())
    monkeypatch.setattr(publish_youtube, "build", lambda *a, **kw: _FakeYoutube())

    rc = publish_youtube.publish_youtube(video_file, strict=True, cover_path=cover_file)
    assert rc == 0
    body = captured["video_insert_body"]
    assert body["snippet"]["description"].endswith("#Shorts")
    assert body["snippet"]["tags"] == ["AI", "GitHub", "Shorts", "Open Source"]
    assert captured["thumb_video_id"] == "vid_123"
    assert captured["comment_body"]["snippet"]["topLevelComment"]["snippet"]["textOriginal"] == (
        "Pinned repos here. Comment REPO!"
    )


def test_publish_instagram_passes_optional_cover_url_and_ig_caption(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    timeline_file = tmp_path / "timeline.json"
    timeline_file.write_text(
        json.dumps(
            {
                "title": "Fallback Title",
                "pinned_comment": "Fallback Comment",
                "platform_copy": {
                    "ig_caption": "Punchy hook!\n\nComment REPO!\n#AI #OpenSource #GitHub #DevTools #FutureSignalAI"
                },
            }
        ),
        encoding="utf-8",
    )
    video_file = tmp_path / "daily_short.mp4"
    video_file.write_bytes(b"fake-mp4")

    post_calls: list[dict[str, object]] = []

    class _FakeResp:
        ok = True
        status_code = 200
        text = "{}"

        def __init__(self, payload: dict[str, object]) -> None:
            self._payload = payload

        def json(self) -> dict[str, object]:
            return self._payload

    def _fake_post(url: str, data=None, headers=None, timeout=30):
        post_calls.append({"url": url, "data": data, "headers": headers})
        if url.endswith("/media"):
            return _FakeResp({"id": "cnt_999", "uri": "https://rupload.facebook.com/mock/cnt_999"})
        if "rupload.facebook.com" in url:
            return _FakeResp({"success": True})
        return _FakeResp({"id": "med_777"})

    def _fake_get(url: str, params=None, timeout=20):
        return _FakeResp({"status_code": "FINISHED"})

    monkeypatch.setattr(publish_instagram, "TIMELINE_PATH", timeline_file)
    monkeypatch.setenv("IG_CH01_USER_ID", "178414000000")
    monkeypatch.setenv("IG_CH01_ACCESS_TOKEN", "ig_test_token")
    monkeypatch.setattr(publish_instagram.requests, "post", _fake_post)
    monkeypatch.setattr(publish_instagram.requests, "get", _fake_get)

    rc = publish_instagram.publish_instagram(
        video_file,
        strict=True,
        cover_url="https://example.com/out/cover.png",
    )
    assert rc == 0
    init_data = post_calls[0]["data"]
    assert init_data["cover_url"] == "https://example.com/out/cover.png"
    assert "Comment REPO!" in init_data["caption"]

    post_calls.clear()
    rc_no_cover = publish_instagram.publish_instagram(video_file, strict=True, cover_url=None)
    assert rc_no_cover == 0
    assert "cover_url" not in post_calls[0]["data"]


def test_normalize_text_for_tts_and_503_cascade(monkeypatch: pytest.MonkeyPatch) -> None:
    import types

    # 1. REPO/REPOS/SaaS pronunciation + tag stripping by tier
    assert (
        voice_and_align.normalize_text_for_tts("Comment REPO [chuckle] for SaaS", tier="pocket-tts")
        == "Comment repo for sass"
    )
    assert (
        voice_and_align.normalize_text_for_tts("Three REPOS [sigh] replace SaaS tools.", tier="kokoro-onnx")
        == "Three repos replace sass tools."
    )
    assert (
        voice_and_align.normalize_text_for_tts("Comment REPO [chuckle] for SaaS", tier="chatterbox")
        == "Comment repo [chuckle] for sass"
    )

    # 2. 503/429 retry cascade (10s, 20s backoff) + GEMINI_MODEL override
    assert scout_and_direct.GEMINI_RETRY_BACKOFFS_SEC == (10, 20)
    sleeps: list[int] = []
    calls: list[str] = []
    monkeypatch.setattr(scout_and_direct.time, "sleep", lambda s: sleeps.append(s))
    monkeypatch.setenv("GEMINI_MODEL", "custom-override")

    fake_repos = [
        {
            "repo_name": "a/alpha",
            "short_name": "alpha",
            "stars": 1500,
            "tagline": "Alpha AI tool",
            "language": "Python",
            "license": "MIT",
        },
        {
            "repo_name": "b/beta",
            "short_name": "beta",
            "stars": 2500,
            "tagline": "Beta AI tool",
            "language": "Rust",
            "license": "MIT",
        },
        {
            "repo_name": "c/gamma",
            "short_name": "gamma",
            "stars": 800,
            "tagline": "Gamma AI tool",
            "language": "Go",
            "license": "MIT",
        },
    ]
    valid_sheet = scout_and_direct.build_deterministic_director_sheet(fake_repos)

    fake_genai = types.ModuleType("google.genai")
    fake_types = types.ModuleType("google.genai.types")
    fake_types.GenerateContentConfig = lambda **kw: kw  # type: ignore[attr-defined]

    class _FakeModels:
        def generate_content(self, model, contents, config):
            calls.append(model)
            if model == "custom-override":
                raise RuntimeError("503 UNAVAILABLE")
            if model == "gemini-3.5-flash-lite":
                raise RuntimeError("429 RESOURCE_EXHAUSTED")
            if model == "gemini-3.8-flash":
                return types.SimpleNamespace(text=json.dumps(valid_sheet))
            raise AssertionError(f"Unexpected model call: {model}")

    fake_genai.Client = lambda api_key: types.SimpleNamespace(models=_FakeModels())  # type: ignore[attr-defined]
    fake_genai.types = fake_types  # type: ignore[attr-defined]
    fake_google = types.ModuleType("google")
    fake_google.genai = fake_genai  # type: ignore[attr-defined]

    monkeypatch.setitem(sys.modules, "google", fake_google)
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai)
    monkeypatch.setitem(sys.modules, "google.genai.types", fake_types)

    res = scout_and_direct.call_gemini_director(fake_repos, "fake-key")
    assert calls == [
        "custom-override",
        "custom-override",
        "custom-override",
        "gemini-3.5-flash-lite",
        "gemini-3.5-flash-lite",
        "gemini-3.5-flash-lite",
        "gemini-3.8-flash",
    ]
    assert sleeps == [10, 20, 10, 20]
    assert res["source_mode"] == "gemini:gemini-3.8-flash"




#!/usr/bin/env python3
"""
Module 2: Brain & Re-Hook Director (pipeline/scout_and_direct.py)
Scouts 3 trending free AI/dev repos via GitHub Search API and produces
work/director_sheet.json via Gemini 2.5 Flash (or deterministic local fallback
ONLY when CI != true and GEMINI_API_KEY is unset).
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

import requests

ROOT_DIR = Path(__file__).resolve().parent.parent
WORK_DIR = ROOT_DIR / "work"
OUTPUT_PATH = WORK_DIR / "director_sheet.json"

GEMINI_MODEL_CASCADE = [
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "gemini-3.6-flash",
    "gemini-3.1-flash-lite",
]
GEMINI_RETRY_BACKOFFS_SEC = (10, 20)

VALID_SFX_FILES = {"whoosh_air.wav", "sub_thump.wav", "mech_click.wav"}
LEGACY_SFX_MAP = {
    "boom.wav": "sub_thump.wav",
    "whoosh.wav": "whoosh_air.wav",
    "pop.wav": "mech_click.wav",
    "tick.wav": "mech_click.wav",
    "ding.wav": "mech_click.wav",
}
VISUAL_ARCHETYPES = (
    "kinetic_hook",
    "isometric_demo",
    "benchmark_race",
    "node_collapse",
    "dm_mockup_cta",
)
LOOP_NODES = ("HOOK", "REPO 01", "REPO 02", "REPO 03", "UNLOCK")
BANNED_STARTERS = (
    "yeah",
    "okay",
    "ok",
    "so",
    "um",
    "uh",
    "well",
    "basically",
    "first up",
    "next up",
    "next",
    "finally",
)

CAMERA_MOVES = ("snap_push", "whip_left", "whip_right", "dolly_pull", "impact_shake")
ENTRY_PHYSICS = ("anticipation_overshoot", "whip_smear", "slam_settle")
SURFACE_MOODS = ("apple_light", "spotlight_invert", "terminal_dark")
FOCAL_TARGETS = ("header", "terminal", "flow_nodes", "cta")
TRANSITIONS_IN = ("whip_cut", "zoom_through", "flash_cut")

DEFAULT_SHOT_DIRECTIONS = [
    {
        "camera_move": "snap_push",
        "entry_physics": "anticipation_overshoot",
        "surface_mood": "apple_light",
        "focal_target": "header",
        "transition_in": "flash_cut",
    },
    {
        "camera_move": "whip_left",
        "entry_physics": "whip_smear",
        "surface_mood": "spotlight_invert",
        "focal_target": "terminal",
        "transition_in": "whip_cut",
    },
    {
        "camera_move": "whip_right",
        "entry_physics": "anticipation_overshoot",
        "surface_mood": "apple_light",
        "focal_target": "flow_nodes",
        "transition_in": "zoom_through",
    },
    {
        "camera_move": "dolly_pull",
        "entry_physics": "slam_settle",
        "surface_mood": "spotlight_invert",
        "focal_target": "terminal",
        "transition_in": "flash_cut",
    },
    {
        "camera_move": "impact_shake",
        "entry_physics": "slam_settle",
        "surface_mood": "terminal_dark",
        "focal_target": "cta",
        "transition_in": "zoom_through",
    },
]

AI_DEV_KEYWORDS = {
    "ai",
    "llm",
    "llms",
    "agent",
    "agents",
    "mcp",
    "rag",
    "inference",
    "model",
    "models",
    "cli",
    "developer",
    "dev",
    "devtools",
    "code",
    "coding",
    "copilot",
    "automation",
    "workflow",
    "vector",
    "embedding",
    "embeddings",
    "prompt",
    "gpu",
    "neural",
    "whisper",
    "vision",
    "transformer",
    "terminal",
    "sdk",
    "assistant",
    "benchmark",
    "eval",
    "evals",
    "compiler",
    "debugger",
    "sandbox",
}

PERMISSIVE_LICENSES = {
    "mit",
    "apache-2.0",
    "bsd-2-clause",
    "bsd-3-clause",
    "isc",
    "mpl-2.0",
    "unlicense",
    "gpl-3.0",
    "agpl-3.0",
    "lgpl-3.0",
}

ACCENT_PALETTE = ["#2563EB", "#0EA5E9", "#7C3AED", "#059669", "#EA580C"]


def _is_ci() -> bool:
    return os.environ.get("CI", "").strip().lower() == "true"


def _github_headers() -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "FutureSignalAI-Radar/1.0",
    }
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _score_repo(repo: dict[str, Any]) -> tuple[int, bool]:
    if repo.get("archived") or repo.get("fork") or repo.get("disabled"):
        return (-1, False)

    full_name = str(repo.get("full_name") or "").strip()
    desc = str(repo.get("description") or "").strip()
    if not full_name or len(desc) < 12:
        return (-1, False)

    # Reject obvious spam, awesome-lists, or pure cheatsheet repos without tooling
    lower_name = full_name.lower()
    if "awesome-" in lower_name or ("tutorial" in lower_name and "cheatsheet" in lower_name):
        return (-1, False)

    # Check ASCII/English readability of description
    ascii_ratio = sum(1 for ch in desc if ord(ch) < 128) / max(len(desc), 1)
    if ascii_ratio < 0.85:
        return (-1, False)

    topics = [str(t).lower() for t in (repo.get("topics") or [])]
    haystack = f"{lower_name} {desc.lower()} {' '.join(topics)}"
    tokens = set(re.findall(r"[a-z0-9\-]+", haystack))

    kw_hits = len(tokens & AI_DEV_KEYWORDS)
    if kw_hits == 0:
        return (-1, False)

    license_info = repo.get("license") or {}
    spdx = str(license_info.get("spdx_id") or "").lower()
    license_bonus = 3 if spdx in PERMISSIVE_LICENSES else 0

    stars = int(repo.get("stargazers_count") or 0)
    score = kw_hits * 5 + license_bonus + min(stars // 50, 20)
    return (score, True)


def _clean_tagline(desc: str, max_words: int = 8) -> str:
    clean = re.sub(r"https?://\S+", "", desc)
    clean = re.sub(r"[^\w\s\-\+\./]", " ", clean)
    clean = re.sub(r"\s+", " ", clean).strip(" .,-:")
    # Prefer the first complete sentence if it's concise
    first_sent = re.split(r"\.\s+", clean, maxsplit=1)[0].strip(" .,-:")
    if len(first_sent.split()) >= 3:
        clean = first_sent
    words = clean.split()
    if len(words) > max_words:
        words = words[:max_words]
    tagline = " ".join(words).rstrip(" .,-:")
    return tagline if tagline else "Open-source AI developer tool"


def _speakable_repo_name(full_name: str) -> str:
    short = full_name.split("/")[-1]
    short = re.sub(r"[-_]+", " ", short).strip()
    return short or full_name


def fetch_trending_repos(limit: int = 3) -> list[dict[str, Any]]:
    """Query GitHub Search API and pick 3 genuinely useful free AI/dev repos."""
    now = dt.datetime.now(dt.timezone.utc)
    queries = []
    for days in (7, 14, 30):
        since = (now - dt.timedelta(days=days)).strftime("%Y-%m-%d")
        queries.append(f"created:>{since}")
    queries.append("topic:ai stars:>100")

    headers = _github_headers()
    candidates: dict[str, tuple[int, dict[str, Any]]] = {}

    last_error: Exception | None = None
    for q in queries:
        url = "https://api.github.com/search/repositories"
        params = {
            "q": q,
            "sort": "stars",
            "order": "desc",
            "per_page": 30,
        }
        try:
            resp = requests.get(url, params=params, headers=headers, timeout=20)
            resp.raise_for_status()
            items = resp.json().get("items") or []
        except Exception as exc:
            last_error = exc
            continue

        for item in items:
            score, ok = _score_repo(item)
            if not ok:
                continue
            full_name = str(item["full_name"])
            if full_name not in candidates or score > candidates[full_name][0]:
                candidates[full_name] = (
                    score,
                    {
                        "repo_name": full_name,
                        "short_name": _speakable_repo_name(full_name),
                        "stars": int(item.get("stargazers_count") or 0),
                        "tagline": _clean_tagline(str(item.get("description") or "")),
                        "description": str(item.get("description") or "").strip(),
                        "language": str(item.get("language") or "Python"),
                        "html_url": str(item.get("html_url") or f"https://github.com/{full_name}"),
                        "license": str((item.get("license") or {}).get("spdx_id") or "Open Source"),
                    },
                )
        if len(candidates) >= limit:
            break

    if len(candidates) < limit:
        if _is_ci():
            raise RuntimeError(
                f"GitHub Search API returned insufficient AI/dev repos ({len(candidates)}/{limit}). "
                f"Last error: {last_error}"
            )
        # Local offline fallback only if GitHub API unreachable
        print(
            f"[WARN] GitHub Search API returned {len(candidates)} repos locally ({last_error}); "
            "filling remaining slots with deterministic local reference repos.",
            file=sys.stderr,
        )
        fallback_pool = [
            {
                "repo_name": "browser-use/browser-use",
                "short_name": "browser use",
                "stars": 52400,
                "tagline": "Make websites accessible for AI agents",
                "description": "Make websites accessible for AI agents",
                "language": "Python",
                "html_url": "https://github.com/browser-use/browser-use",
                "license": "MIT",
            },
            {
                "repo_name": "astral-sh/uv",
                "short_name": "uv",
                "stars": 44800,
                "tagline": "Extremely fast Python package and project manager",
                "description": "Extremely fast Python package and project manager",
                "language": "Rust",
                "html_url": "https://github.com/astral-sh/uv",
                "license": "MIT",
            },
            {
                "repo_name": "ollama/ollama",
                "short_name": "ollama",
                "stars": 128000,
                "tagline": "Run local open-weight AI models in seconds",
                "description": "Get up and running with local large language models",
                "language": "Go",
                "html_url": "https://github.com/ollama/ollama",
                "license": "MIT",
            },
        ]
        for fb in fallback_pool:
            if fb["repo_name"] not in candidates:
                candidates[fb["repo_name"]] = (1, fb)

    ranked = sorted(candidates.values(), key=lambda x: (x[0], x[1]["stars"]), reverse=True)
    return [entry[1] for entry in ranked[:limit]]


def sanitize_title(raw_title: str, fallback_topic: str = "AI GitHub Repos") -> str:
    """Enforce 45-58 chars and zero '...'."""
    title = raw_title.replace("...", "").replace("…", "").strip()
    title = re.sub(r"\s+", " ", title).strip(" -:|,.")
    if not title:
        title = fallback_topic
    if len(title) > 58:
        trimmed = title[:58]
        if " " in trimmed:
            trimmed = trimmed.rsplit(" ", 1)[0]
        title = trimmed.strip(" -:|,.") or title[:58]
    if len(title) < 45:
        suffixes = [
            " You Need Today",
            " Built For Speed",
            " Developers Love Now",
            " Worth Bookmarking",
        ]
        for suf in suffixes:
            if len(title) + len(suf) <= 58:
                title = f"{title}{suf}".strip()
                if len(title) >= 45:
                    break
    while len(title) < 45:
        pad = f" {fallback_topic}"
        if len(title) + len(pad) <= 58:
            title = (title + pad).strip()
        else:
            title = (title + " Free Open Source Tools")[:58].rstrip()
            break
    if len(title) > 58:
        title = title[:58].rsplit(" ", 1)[0].strip()
    return title


def strip_banned_starters(text: str) -> str:
    """Strip any SSML tags, filler starters, and lazy list transitions ('First up', 'Next', 'Finally')."""
    plain = re.sub(r"<[^>]+>", " ", text)
    plain = re.sub(r"\s+", " ", plain).strip()
    sentences = re.split(r"(?<=[.!?])\s+", plain)
    cleaned_sentences: list[str] = []
    starter_re = re.compile(
        r"^(?:" + "|".join(BANNED_STARTERS) + r")(?:[\s,:\-!\u2014\u2013.]+|$)",
        re.IGNORECASE,
    )
    for sent in sentences:
        s = sent.strip()
        leading_tags: list[str] = []
        while True:
            tag_match = re.match(r"^(\[[^\]]+\])\s*", s)
            if not tag_match:
                break
            leading_tags.append(tag_match.group(1))
            s = s[tag_match.end():].strip()

        while s and starter_re.match(s):
            s = starter_re.sub("", s, count=1).strip()

        # Also remove lazy list phrases after mid-sentence dashes/semicolons/commas
        s = re.sub(
            r"(?:^|(?<=[\u2014\u2013;]\s)|(?<=,\s))\b(?:first\s+up|next\s+up|finally)\b[\s,:\-]*",
            "",
            s,
            flags=re.IGNORECASE,
        ).strip()
        s = re.sub(
            r"(?:^|(?<=[\u2014\u2013;]\s))\bnext\b[\s,:\-\u2014\u2013]+",
            "",
            s,
            flags=re.IGNORECASE,
        ).strip()

        if s:
            s = s[0].upper() + s[1:]
            if leading_tags:
                s = f"{' '.join(leading_tags)} {s}"
            cleaned_sentences.append(s)
    result = " ".join(cleaned_sentences).strip()
    return result or "Check out this open source tool right now."


def format_spoken_stars(stars: int) -> str:
    """Format star counts >= 1000 into natural spoken form (e.g. 1423 -> '1.4K')."""
    val = max(0, int(stars))
    if val < 1000:
        return str(val)
    if val >= 1_000_000:
        formatted = f"{val / 1_000_000.0:.1f}".rstrip("0").rstrip(".")
        return f"{formatted}M"
    formatted = f"{val / 1000.0:.1f}".rstrip("0").rstrip(".")
    return f"{formatted}K"


def _normalize_spoken_stars_in_narration(narration: str, repos: list[dict[str, Any]]) -> str:
    """Convert raw star integers >= 1000 in narration_text into natural speech (e.g. '1.4K')."""
    def _repl(match: re.Match[str]) -> str:
        raw_digits = match.group(1).replace(",", "")
        return format_spoken_stars(int(raw_digits))

    out = re.sub(
        r"\b(\d{1,3}(?:,\d{3})+|\d{4,})\b(?=\s+(?:GitHub\s+)?stars?\b)",
        _repl,
        narration,
        flags=re.IGNORECASE,
    )
    for r in repos:
        stars_int = int(r.get("stars") or 0)
        if stars_int >= 1000:
            spoken = format_spoken_stars(stars_int)
            out = re.sub(rf"\b{stars_int:,}\b", spoken, out)
            out = re.sub(rf"\b{stars_int}\b", spoken, out)
    return out


def _avoid_stuttered_repo_intro(short_name: str, tagline: str) -> str:
    """Prevent stuttering/repeated repo names like 'nanolize: Nanolize any repository'."""
    clean_name = short_name.strip()
    clean_tag = re.sub(r"\s+", " ", tagline).strip()
    if not clean_name:
        return clean_tag
    name_parts = [re.escape(p) for p in re.split(r"[-_\s]+", clean_name) if p]
    if name_parts:
        flex_pattern = r"[-_\s]*".join(name_parts)
        if re.match(rf"^{flex_pattern}\b", clean_tag, flags=re.IGNORECASE):
            return clean_tag
    return f"{clean_name}: {clean_tag}"


def _derive_scene_terminal_and_flow(
    idx: int,
    repo: dict[str, Any] | None,
) -> tuple[str, list[str]]:
    """Derive repo-specific terminal_cmd and 3-node architecture flow_nodes."""
    if idx == 0 or repo is None and idx == 0:
        return (
            "npx ai-radar@latest --scan trending --top 3",
            ["GitHub API", "AI Filter", "Top 3 Picks"],
        )
    if idx == 4 or repo is None:
        return (
            'echo "REPO" | radar-dm --send-all 3',
            ["Comment REPO", "Auto DM", "3 Repo Links"],
        )

    repo_name = str(repo.get("repo_name") or "owner/tool")
    pkg = re.sub(r"[^a-zA-Z0-9._-]", "", repo_name.split("/")[-1]).lower() or "tool"
    lang = str(repo.get("language") or "Python").strip()
    lang_l = lang.lower()
    desc = f"{repo_name} {repo.get('description') or ''} {repo.get('tagline') or ''}".lower()

    if "mcp" in desc or "bridge" in desc:
        if any(k in lang_l for k in ("typescript", "javascript")):
            terminal_cmd = f"npx -y {pkg}@latest --mcp"
        elif "rust" in lang_l:
            terminal_cmd = f"cargo install {pkg} && {pkg} --mcp"
        else:
            terminal_cmd = f"uvx {pkg} --bridge --port 9001"
    elif "rust" in lang_l:
        terminal_cmd = f"cargo install {pkg} && {pkg} scan ./bin"
    elif lang_l == "go":
        terminal_cmd = f"go install github.com/{repo_name}@latest"
    elif any(k in lang_l for k in ("typescript", "javascript")):
        terminal_cmd = f"npx -y {pkg}@latest --init"
    else:
        terminal_cmd = f"pip install {pkg} && {pkg} --start"

    if len(terminal_cmd) > 48:
        terminal_cmd = f"pip install {pkg} && {pkg} run"

    if "mcp" in desc and "blender" in desc:
        flow_nodes = ["AI Client", "MCP Bridge", "Blender Scene"]
    elif any(k in desc for k in ("reverse engineering", "decompile", "binar")):
        flow_nodes = ["Raw Binary", "Byte Engine", "Agent Context"]
    elif any(k in desc for k in ("nano", "compress", "prune", "half the code")):
        flow_nodes = ["Full Repo", "AST Pruner", "Nano Core"]
    elif any(k in desc for k in ("browser", "website", "dom", "scrape")):
        flow_nodes = ["Prompt Task", "DOM Agent", "Web Action"]
    elif any(k in desc for k in ("rag", "vector", "embedding")):
        flow_nodes = ["Docs Input", "Vector Index", "Grounded LLM"]
    elif "mcp" in desc:
        flow_nodes = ["Agent Host", "MCP Server", "Live Tools"]
    elif any(k in desc for k in ("cli", "terminal", "shell")):
        flow_nodes = ["Shell Input", f"{pkg[:12]} CLI", "Fast Output"]
    else:
        flow_nodes = [f"{lang[:10] or 'Code'} Input", f"{pkg[:14]}", "Local Output"]

    return terminal_cmd, flow_nodes


def _plain_spoken_words(narration_text: str) -> list[str]:
    no_tags = re.sub(r"<[^>]+>|\[[^\]]+\]", " ", narration_text)
    return re.findall(r"[A-Za-z0-9']+", no_tags)


def normalize_sfx_triggers(triggers: Any, narration_text: str, default_sfx: str = "mech_click.wav") -> list[dict[str, Any]]:
    words = _plain_spoken_words(narration_text)
    lower_words = [w.lower() for w in words]
    normalized: list[dict[str, Any]] = []
    safe_default = LEGACY_SFX_MAP.get(default_sfx, default_sfx)
    if safe_default not in VALID_SFX_FILES:
        safe_default = "mech_click.wav"

    if isinstance(triggers, list):
        for trig in triggers:
            if not isinstance(trig, dict):
                continue
            kw = str(trig.get("keyword") or "").strip()
            raw_sfx = str(trig.get("sfx_file") or safe_default).strip()
            sfx_file = LEGACY_SFX_MAP.get(raw_sfx, raw_sfx)
            if sfx_file not in VALID_SFX_FILES:
                sfx_file = safe_default
            offset_ms = int(trig.get("offset_ms") if trig.get("offset_ms") is not None else -80)
            kw_clean = re.sub(r"[^A-Za-z0-9']", "", kw).lower()
            if kw_clean and kw_clean in lower_words:
                matched_word = words[lower_words.index(kw_clean)]
            elif words:
                matched_word = words[min(1, len(words) - 1)]
            else:
                continue
            normalized.append(
                {
                    "keyword": matched_word,
                    "sfx_file": sfx_file,
                    "offset_ms": offset_ms,
                }
            )

    if not normalized and words:
        normalized.append(
            {
                "keyword": words[0],
                "sfx_file": safe_default,
                "offset_ms": -80,
            }
        )
    return normalized


def _parse_float(val: Any, fallback: float) -> float:
    if val is None or isinstance(val, bool):
        return fallback
    if isinstance(val, (int, float)):
        return float(val)
    m = re.search(r"-?\d+(?:\.\d+)?", str(val).replace(",", ""))
    return float(m.group(0)) if m else fallback


def _derive_visual_payload(
    idx: int,
    repo: dict[str, Any] | None,
    repos: list[dict[str, Any]],
    cover_headline: str,
    terminal_cmd: str,
    flow_nodes: list[str],
) -> dict[str, Any]:
    """Derive a structured, repo-accurate visual_payload for each visual_archetype."""
    archetype = VISUAL_ARCHETYPES[idx]

    if archetype == "kinetic_hook":
        total_stars = sum(int(r.get("stars") or 0) for r in repos)
        return {
            "kind": "kinetic_hook",
            "kinetic_words": ["STOP", "PAYING", "MONTHLY"],
            "shatter_pills": ["$20/mo Copilot", "$29/mo SaaS API", "$49/mo Cloud UI"],
            "sub_badge": f"3 FREE REPOS · {total_stars:,}+ STARS",
        }

    if archetype == "isometric_demo":
        r = repo or (repos[0] if repos else {"repo_name": "owner/tool", "stars": 1000, "language": "Python", "license": "MIT", "description": ""})
        desc = f"{r.get('repo_name', '')} {r.get('description', '')} {r.get('tagline', '')}".lower()
        lang = str(r.get("language") or "Python").strip()
        lic = str(r.get("license") or "MIT").upper()
        if lic in {"NOASSERTION", ""}:
            lic = "OPEN SOURCE"
        if "blender" in desc or "3d" in desc or "mesh" in desc:
            stage_label = "3D MESH MCP STAGE"
        elif "browser" in desc or "web" in desc or "dom" in desc:
            stage_label = "LIVE DOM AGENT STAGE"
        elif "mcp" in desc:
            stage_label = "LIVE MCP VIEWPORT"
        else:
            stage_label = f"LIVE {lang.upper()[:12]} VIEWPORT"
        return {
            "kind": "isometric_demo",
            "stage_label": stage_label,
            "prompt_text": terminal_cmd[:52],
            "ui_nodes": [str(n)[:20] for n in (flow_nodes[:3] if len(flow_nodes) >= 3 else ["Input", "Engine", "Output"])],
            "status_metric": f"{lic} · {int(r.get('stars') or 0):,} ★",
        }

    if archetype == "benchmark_race":
        r = repo or (repos[1] if len(repos) > 1 else {"repo_name": "owner/fast-tool", "stars": 1000, "language": "Rust", "license": "MIT", "description": ""})
        desc = f"{r.get('repo_name', '')} {r.get('description', '')} {r.get('tagline', '')}".lower()
        lang = str(r.get("language") or "Rust").strip()
        if any(k in desc for k in ("package", "pip", "uv", "install", "resolver")):
            metric_title = "DEPENDENCY RESOLVE SPEED"
            baseline_label = "Legacy Pip Stack"
            baseline_metric_text = "1,840 ms"
            metric_start = 1840.0
            metric_end = 42.0
            metric_unit = " ms"
        elif any(k in desc for k in ("reverse", "binary", "decompile", "scan")):
            metric_title = "BINARY ANALYSIS SPEED"
            baseline_label = "Manual Disassembly"
            baseline_metric_text = "1.0x"
            metric_start = 1.0
            metric_end = 18.4
            metric_unit = "x FASTER"
        elif "rust" in lang.lower() or "go" in lang.lower():
            metric_title = f"{lang.upper()} EXECUTION SPEED"
            baseline_label = "Cloud Wrapper Stack"
            baseline_metric_text = "920 ms"
            metric_start = 920.0
            metric_end = 28.0
            metric_unit = " ms"
        else:
            metric_title = "LOCAL WORKFLOW THROUGHPUT"
            baseline_label = "Paid Cloud Stack"
            baseline_metric_text = "1.0x"
            metric_start = 1.0
            metric_end = 12.5
            metric_unit = "x FASTER"
        return {
            "kind": "benchmark_race",
            "metric_title": metric_title,
            "baseline_label": baseline_label,
            "baseline_pct": 28,
            "baseline_metric_text": baseline_metric_text,
            "repo_label": str(r.get("repo_name") or "open-source-repo")[:32],
            "repo_metric_start": metric_start,
            "repo_metric_end": metric_end,
            "repo_metric_unit": metric_unit,
            "finish_badge": f"ZERO CLOUD LOCK-IN · {int(r.get('stars') or 0):,} ★",
        }

    if archetype == "node_collapse":
        r = repo or (repos[2] if len(repos) > 2 else {"repo_name": "owner/core-tool", "stars": 1000, "language": "Python", "license": "MIT", "description": ""})
        repo_name = str(r.get("repo_name") or "owner/tool")
        desc = f"{repo_name} {r.get('description', '')} {r.get('tagline', '')}".lower()
        pkg = re.sub(r"[^a-zA-Z0-9_-]", "", repo_name.split("/")[-1]) or "core"
        lang = str(r.get("language") or "Python").strip().lower()
        lic = str(r.get("license") or "MIT").upper()
        if lic in {"NOASSERTION", ""}:
            lic = "OPEN SOURCE"
        if "rust" in lang:
            ext = ".rs"
            base_names = ["main", "lib", "ast", "parser", "graph", "vm", "cli", "tok", "mem", "io", "net", "ops", "hash", "sync", "idx", "cfg", "mod", "bin"]
        elif "typescript" in lang or "javascript" in lang:
            ext = ".ts"
            base_names = ["index", "agent", "mcp", "route", "schema", "graph", "cli", "store", "types", "hooks", "eval", "cache", "auth", "sync", "pipe", "node", "edge", "core"]
        elif "go" in lang:
            ext = ".go"
            base_names = ["main", "serve", "model", "llm", "cuda", "gguf", "api", "cli", "store", "hash", "kv", "ctx", "pool", "net", "sync", "io", "mem", "run"]
        else:
            ext = ".py"
            base_names = ["main", "ast", "graph", "prune", "core", "agent", "cli", "embed", "chunk", "index", "model", "serve", "utils", "cache", "mcp", "eval", "pipe", "pack"]
        orbit_labels = [f"{name}{ext}" for name in base_names[:18]]

        if any(k in desc for k in ("nano", "compress", "prune", "half the code", "shrink", "context", "pack")):
            stage_title = "REPO CONTEXT COMPRESSION"
            before_val, after_val, unit = 142.0, 1.8, "MB"
        elif any(k in desc for k in ("model", "llm", "inference", "ollama", "gguf", "local")):
            stage_title = "LOCAL MODEL CONSOLIDATION"
            before_val, after_val, unit = 18.0, 1.0, "NODE"
        elif any(k in desc for k in ("reverse", "binary", "decompile", "scan")):
            stage_title = "BINARY MODULE REDUCTION"
            before_val, after_val, unit = 64.0, 1.0, "ENGINE"
        else:
            stage_title = "UNIFIED WORKFLOW CORE"
            before_val, after_val, unit = 18.0, 1.0, "CORE"

        return {
            "kind": "node_collapse",
            "stage_title": stage_title,
            "orbit_labels": orbit_labels,
            "core_label": pkg.upper()[:16],
            "before_value": before_val,
            "after_value": after_val,
            "unit": unit,
            "result_badge": f"100% FREE · {lic}",
        }

    # dm_mockup_cta
    return {
        "kind": "dm_mockup_cta",
        "account_handle": "@futuresignal.ai",
        "comment_keyword": "REPO",
        "dm_sender": "Future Signal AI",
        "dm_message": "Future Signal AI sent you 3 GitHub links",
        "dm_repo_list": [str(r.get("repo_name") or "") for r in repos[:3] if r.get("repo_name")],
    }


def _normalize_visual_payload(
    raw_payload: Any,
    idx: int,
    repo: dict[str, Any] | None,
    repos: list[dict[str, Any]],
    cover_headline: str,
    terminal_cmd: str,
    flow_nodes: list[str],
) -> dict[str, Any]:
    defaults = _derive_visual_payload(idx, repo, repos, cover_headline, terminal_cmd, flow_nodes)
    src = raw_payload if isinstance(raw_payload, dict) else {}
    kind = VISUAL_ARCHETYPES[idx]

    if kind == "kinetic_hook":
        raw_words = src.get("kinetic_words")
        if isinstance(raw_words, list) and any(str(w).strip() for w in raw_words):
            candidate_words = [str(w).strip().upper()[:14] for w in raw_words if str(w).strip()][:4]
            if any(w in {"WORD1", "WORD2", "WORD3"} for w in candidate_words):
                kinetic_words = defaults["kinetic_words"]
            else:
                kinetic_words = candidate_words
        else:
            kinetic_words = defaults["kinetic_words"]
        raw_pills = src.get("shatter_pills")
        if isinstance(raw_pills, list) and len([p for p in raw_pills if str(p).strip()]) >= 3:
            shatter_pills = [str(p).strip()[:22] for p in raw_pills if str(p).strip()][:3]
        else:
            shatter_pills = defaults["shatter_pills"]
        sub_badge = str(src.get("sub_badge") or defaults["sub_badge"]).strip()[:38]
        return {
            "kind": "kinetic_hook",
            "kinetic_words": kinetic_words,
            "shatter_pills": shatter_pills,
            "sub_badge": sub_badge,
        }

    if kind == "isometric_demo":
        raw_nodes = src.get("ui_nodes")
        if isinstance(raw_nodes, list) and len([n for n in raw_nodes if str(n).strip()]) >= 3:
            ui_nodes = [str(n).strip()[:20] for n in raw_nodes if str(n).strip()][:3]
        else:
            ui_nodes = defaults["ui_nodes"]
        return {
            "kind": "isometric_demo",
            "stage_label": str(src.get("stage_label") or defaults["stage_label"]).strip().upper()[:28],
            "prompt_text": str(src.get("prompt_text") or defaults["prompt_text"]).strip()[:52],
            "ui_nodes": ui_nodes,
            "status_metric": str(src.get("status_metric") or defaults["status_metric"]).strip()[:28],
        }

    if kind == "benchmark_race":
        pct = int(round(_parse_float(src.get("baseline_pct"), float(defaults["baseline_pct"]))))
        pct = max(12, min(48, pct))
        raw_repo_label = str(src.get("repo_label") or "").strip()
        if not raw_repo_label or raw_repo_label.lower() in {"owner/repo", "repo", "repo2"}:
            repo_label = defaults["repo_label"]
        else:
            repo_label = raw_repo_label[:34]
        return {
            "kind": "benchmark_race",
            "metric_title": str(src.get("metric_title") or defaults["metric_title"]).strip().upper()[:34],
            "baseline_label": str(src.get("baseline_label") or defaults["baseline_label"]).strip()[:26],
            "baseline_pct": pct,
            "baseline_metric_text": str(src.get("baseline_metric_text") or defaults["baseline_metric_text"]).strip()[:18],
            "repo_label": repo_label,
            "repo_metric_start": _parse_float(src.get("repo_metric_start"), float(defaults["repo_metric_start"])),
            "repo_metric_end": _parse_float(src.get("repo_metric_end"), float(defaults["repo_metric_end"])),
            "repo_metric_unit": str(src.get("repo_metric_unit") or defaults["repo_metric_unit"]).strip()[:14],
            "finish_badge": str(src.get("finish_badge") or defaults["finish_badge"]).strip()[:34],
        }

    if kind == "node_collapse":
        raw_orbits = src.get("orbit_labels")
        if isinstance(raw_orbits, list):
            cleaned_orbits = [str(x).strip()[:14] for x in raw_orbits if str(x).strip()]
        else:
            cleaned_orbits = []
        if not cleaned_orbits:
            cleaned_orbits = list(defaults["orbit_labels"])
        while len(cleaned_orbits) < 18:
            cleaned_orbits.append(cleaned_orbits[len(cleaned_orbits) % len(cleaned_orbits)])
        raw_core = str(src.get("core_label") or "").strip().upper()
        if not raw_core or raw_core in {"REPO", "CORE"}:
            core_label = defaults["core_label"]
        else:
            core_label = raw_core[:16]
        return {
            "kind": "node_collapse",
            "stage_title": str(src.get("stage_title") or defaults["stage_title"]).strip().upper()[:34],
            "orbit_labels": cleaned_orbits[:18],
            "core_label": core_label,
            "before_value": _parse_float(src.get("before_value"), float(defaults["before_value"])),
            "after_value": _parse_float(src.get("after_value"), float(defaults["after_value"])),
            "unit": str(src.get("unit") or defaults["unit"]).strip()[:10],
            "result_badge": str(src.get("result_badge") or defaults["result_badge"]).strip()[:30],
        }

    # dm_mockup_cta: always ensure real repo names from this run
    expected_repos = [str(r.get("repo_name") or "").strip()[:40] for r in repos[:3] if r.get("repo_name")]
    raw_list = src.get("dm_repo_list")
    if (
        isinstance(raw_list, list)
        and len(raw_list) >= 3
        and all("/" in str(x) and str(x).strip().lower() not in {"owner/repo", "repo1", "repo2", "repo3"} for x in raw_list[:3])
    ):
        dm_repo_list = [str(x).strip()[:40] for x in raw_list[:3]]
    else:
        dm_repo_list = expected_repos or defaults["dm_repo_list"]
    return {
        "kind": "dm_mockup_cta",
        "account_handle": str(src.get("account_handle") or defaults["account_handle"]).strip()[:24],
        "comment_keyword": str(src.get("comment_keyword") or "REPO").strip().upper()[:12],
        "dm_sender": str(src.get("dm_sender") or defaults["dm_sender"]).strip()[:26],
        "dm_message": str(src.get("dm_message") or defaults["dm_message"]).strip()[:56],
        "dm_repo_list": dm_repo_list,
    }


def _parse_stars(val: Any, fallback: int) -> int:
    if val is None or isinstance(val, bool):
        return fallback
    if isinstance(val, (int, float)):
        return max(0, int(val))
    s = str(val).strip().replace(",", "").lower()
    if not s:
        return fallback
    m = re.match(r"^(\d+(?:\.\d+)?)\s*([km])?$", s)
    if m:
        num = float(m.group(1))
        suf = m.group(2)
        if suf == "k":
            num *= 1000
        elif suf == "m":
            num *= 1_000_000
        return max(0, int(round(num)))
    digits = re.sub(r"[^\d]", "", s)
    return int(digits) if digits else fallback


def _parse_bool(val: Any, default: bool) -> bool:
    if val is None:
        return default
    if isinstance(val, bool):
        return val
    s = str(val).strip().lower()
    if s in {"true", "1", "yes"}:
        return True
    if s in {"false", "0", "no", ""}:
        return False
    return default


def _normalize_yt_tags(raw_tags: Any, repos: list[dict[str, Any]]) -> list[str]:
    """Return 12-15 targeted YouTube tags whose total length is strictly under 450 chars."""
    candidates: list[str] = []
    if isinstance(raw_tags, list):
        candidates.extend(str(t).strip().lstrip("#") for t in raw_tags if str(t).strip())
    elif isinstance(raw_tags, str) and raw_tags.strip():
        candidates.extend(part.strip().lstrip("#") for part in raw_tags.split(",") if part.strip())

    for r in repos:
        short = _speakable_repo_name(str(r.get("repo_name") or ""))
        lang = str(r.get("language") or "").strip()
        if short and len(short) <= 28:
            candidates.append(short)
        if lang and len(lang) <= 20:
            candidates.append(f"{lang} AI")

    candidates.extend(
        [
            "AI tools",
            "GitHub trending",
            "open source AI",
            "free AI tools",
            "developer tools",
            "coding workflow",
            "local AI",
            "AI agents",
            "MCP server",
            "software engineering",
            "tech shorts",
            "Future Signal AI",
            "automation tools",
            "open source software",
            "programming",
        ]
    )

    tags: list[str] = []
    seen: set[str] = set()
    total_chars = 0
    for cand in candidates:
        clean = re.sub(r"[\r\n,]+", " ", cand).strip()
        if not clean or len(clean) > 35:
            continue
        key = clean.lower()
        if key in seen:
            continue
        # Keep comma-joined length (and sum of tag lengths) strictly under 450 chars
        added_len = len(clean) + (1 if tags else 0)
        if total_chars + added_len >= 450:
            continue
        seen.add(key)
        tags.append(clean)
        total_chars += added_len
        if len(tags) >= 15:
            break
    return tags


def _repo_url(repo: dict[str, Any]) -> str:
    raw_url = str(repo.get("html_url") or "").strip()
    if raw_url.startswith("https://github.com/"):
        return raw_url
    repo_name = str(repo.get("repo_name") or "").strip().lstrip("/")
    return f"https://github.com/{repo_name}"


def _build_platform_copy(
    raw_platform_copy: Any,
    title: str,
    pinned_comment: str,
    repos: list[dict[str, Any]],
) -> dict[str, Any]:
    src = raw_platform_copy if isinstance(raw_platform_copy, dict) else {}
    r1, r2, r3 = repos[0], repos[1], repos[2]
    url1, url2, url3 = _repo_url(r1), _repo_url(r2), _repo_url(r3)

    yt_title = sanitize_title(str(src.get("yt_title") or title))

    default_yt_pinned = (
        f"Direct links to today's 3 open-source AI repos:\n"
        f"1. {url1}\n"
        f"2. {url2}\n"
        f"3. {url3}"
    )
    yt_pinned = str(src.get("yt_pinned_comment") or "").strip()
    if not yt_pinned or not all(u in yt_pinned for u in (url1, url2, url3)) or "comment repo" in yt_pinned.lower():
        yt_pinned = default_yt_pinned

    s1 = r1.get("short_name") or _speakable_repo_name(str(r1.get("repo_name") or "repo 1"))
    s2 = r2.get("short_name") or _speakable_repo_name(str(r2.get("repo_name") or "repo 2"))
    s3 = r3.get("short_name") or _speakable_repo_name(str(r3.get("repo_name") or "repo 3"))

    default_yt_desc = (
        f"Discover three fast-growing free open-source AI developer repositories replacing paid tools right now. "
        f"Featured workflows include {s1} ({r1.get('tagline', '').rstrip('.')}), "
        f"{s2} ({r2.get('tagline', '').rstrip('.')}), and {s3} ({r3.get('tagline', '').rstrip('.')}) without monthly SaaS lock-in.\n\n"
        f"1. {r1['repo_name']} — {url1}\n"
        f"2. {r2['repo_name']} — {url2}\n"
        f"3. {r3['repo_name']} — {url3}\n\n"
        f"#Shorts"
    )
    yt_description = str(src.get("yt_description") or "").strip() or default_yt_desc
    if not all(u in yt_description for u in (url1, url2, url3)):
        yt_description = (
            f"{yt_description.rstrip()}\n\n"
            f"1. {r1['repo_name']} — {url1}\n"
            f"2. {r2['repo_name']} — {url2}\n"
            f"3. {r3['repo_name']} — {url3}"
        )
    if "#shorts" not in yt_description.lower():
        yt_description = f"{yt_description.rstrip()} #Shorts"

    yt_tags = _normalize_yt_tags(src.get("yt_tags"), repos)

    default_ig = (
        f"Stop paying monthly for tools engineers just open-sourced.\n\n"
        f"1) {r1['repo_name']} ({format_spoken_stars(int(r1.get('stars') or 0))} stars) — {r1.get('tagline', '')}\n"
        f"2) {r2['repo_name']} ({format_spoken_stars(int(r2.get('stars') or 0))} stars) — {r2.get('tagline', '')}\n"
        f"3) {r3['repo_name']} ({format_spoken_stars(int(r3.get('stars') or 0))} stars) — {r3.get('tagline', '')}\n\n"
        "Comment REPO and I'll DM you all 3 GitHub links.\n"
        "#AI #OpenSource #GitHub #DevTools #FutureSignalAI"
    )
    ig_caption = str(src.get("ig_caption") or "").strip() or default_ig
    if "comment repo" not in ig_caption.lower():
        ig_caption = f"{ig_caption}\n\nComment REPO for all 3 links."
    hashtags = re.findall(r"#\w+", ig_caption)
    if len(hashtags) != 5:
        body_no_tags = re.sub(r"(?:\s*#\w+)+\s*$", "", ig_caption).strip()
        ig_caption = f"{body_no_tags}\n#AI #OpenSource #GitHub #DevTools #FutureSignalAI"

    default_encore = (
        f"Still paying for tools that just went open source?\n"
        f"Saved you hours of GitHub hunting: {s1}, {s2}, and {s3}.\n"
        "Comment REPO to unlock the full stack in your DMs."
    )
    encore_alt = str(src.get("encore_alt_caption") or "").strip() or default_encore
    if "comment repo" not in encore_alt.lower():
        encore_alt = f"{encore_alt} Comment REPO to unlock all 3 links."

    return {
        "yt_title": yt_title,
        "yt_description": yt_description,
        "yt_tags": yt_tags,
        "yt_pinned_comment": yt_pinned,
        "ig_caption": ig_caption,
        "encore_alt_caption": encore_alt,
    }


def build_deterministic_director_sheet(repos: list[dict[str, Any]]) -> dict[str, Any]:
    r1, r2, r3 = repos[0], repos[1], repos[2]
    s1_name = r1["short_name"]
    s2_name = r2["short_name"]
    s3_name = r3["short_name"]

    intro1 = _avoid_stuttered_repo_intro(s1_name, r1["tagline"])
    intro2 = _avoid_stuttered_repo_intro(s2_name, r2["tagline"])
    intro3 = _avoid_stuttered_repo_intro(s3_name, r3["tagline"])

    spoken1 = format_spoken_stars(r1["stars"])
    spoken2 = format_spoken_stars(r2["stars"])
    spoken3 = format_spoken_stars(r3["stars"])

    cmd0, flow0 = _derive_scene_terminal_and_flow(0, None)
    cmd1, flow1 = _derive_scene_terminal_and_flow(1, r1)
    cmd2, flow2 = _derive_scene_terminal_and_flow(2, r2)
    cmd3, flow3 = _derive_scene_terminal_and_flow(3, r3)
    cmd4, flow4 = _derive_scene_terminal_and_flow(4, None)

    title = sanitize_title("3 Free AI GitHub Repos Replacing Paid Dev Tools")
    cover_headline = "3 FREE AI REPOS"
    pinned_comment = (
        f"Direct links to today's 3 open-source AI repos:\n"
        f"1. {_repo_url(r1)}\n"
        f"2. {_repo_url(r2)}\n"
        f"3. {_repo_url(r3)}"
    )
    platform_copy = _build_platform_copy(None, title, pinned_comment, repos)

    scenes = [
        {
            "id": "scene_1",
            "is_rehook": True,
            "loop_node": LOOP_NODES[0],
            "visual_archetype": VISUAL_ARCHETYPES[0],
            "target_start_sec": 0.0,
            "rehook_beat_sec": 2.0,
            "repo_name": "Future Signal Radar",
            "stars": sum(r["stars"] for r in repos),
            "license": "OPEN SOURCE",
            "tagline": "3 Open-Source Picks Trending Right Now",
            "terminal_cmd": cmd0,
            "flow_nodes": flow0,
            "visual_payload": _derive_visual_payload(0, None, repos, cover_headline, cmd0, flow0),
            "shot_direction": dict(DEFAULT_SHOT_DIRECTIONS[0]),
            "narration_text": (
                "Stop paying monthly for basic AI tools, because developers just starred "
                "three free open source repos that replace them today."
            ),
            "accent_color": ACCENT_PALETTE[0],
            "sfx_triggers": [
                {"keyword": "Stop", "sfx_file": "sub_thump.wav", "offset_ms": -80},
                {"keyword": "three", "sfx_file": "whoosh_air.wav", "offset_ms": -80},
            ],
        },
        {
            "id": "scene_2",
            "is_rehook": True,
            "loop_node": LOOP_NODES[1],
            "visual_archetype": VISUAL_ARCHETYPES[1],
            "target_start_sec": 9.0,
            "rehook_beat_sec": 9.0,
            "repo_name": r1["repo_name"],
            "stars": r1["stars"],
            "license": r1.get("license", "Open Source"),
            "tagline": r1["tagline"],
            "terminal_cmd": cmd1,
            "flow_nodes": flow1,
            "visual_payload": _derive_visual_payload(1, r1, repos, cover_headline, cmd1, flow1),
            "shot_direction": dict(DEFAULT_SHOT_DIRECTIONS[1]),
            "narration_text": (
                f"Replacing your paid workflow starts here. {intro1}, "
                f"already at {spoken1} GitHub stars, yet pick two runs even faster."
            ),
            "accent_color": ACCENT_PALETTE[1],
            "sfx_triggers": [
                {"keyword": "workflow", "sfx_file": "whoosh_air.wav", "offset_ms": -80},
                {"keyword": "stars", "sfx_file": "mech_click.wav", "offset_ms": -80},
            ],
        },
        {
            "id": "scene_3",
            "is_rehook": True,
            "loop_node": LOOP_NODES[2],
            "visual_archetype": VISUAL_ARCHETYPES[2],
            "target_start_sec": 16.0,
            "rehook_beat_sec": 16.0,
            "repo_name": r2["repo_name"],
            "stars": r2["stars"],
            "license": r2.get("license", "Open Source"),
            "tagline": r2["tagline"],
            "terminal_cmd": cmd2,
            "flow_nodes": flow2,
            "visual_payload": _derive_visual_payload(2, r2, repos, cover_headline, cmd2, flow2),
            "shot_direction": dict(DEFAULT_SHOT_DIRECTIONS[2]),
            "narration_text": (
                f"Raw speed is where this pays off. {intro2}, hitting {spoken2} stars "
                "with zero cloud lock-in, before our final drop shrinks the entire stack."
            ),
            "accent_color": ACCENT_PALETTE[2],
            "sfx_triggers": [
                {"keyword": "speed", "sfx_file": "whoosh_air.wav", "offset_ms": -80},
                {"keyword": "zero", "sfx_file": "mech_click.wav", "offset_ms": -80},
            ],
        },
        {
            "id": "scene_4",
            "is_rehook": True,
            "loop_node": LOOP_NODES[3],
            "visual_archetype": VISUAL_ARCHETYPES[3],
            "target_start_sec": 24.0,
            "rehook_beat_sec": 24.0,
            "repo_name": r3["repo_name"],
            "stars": r3["stars"],
            "license": r3.get("license", "Open Source"),
            "tagline": r3["tagline"],
            "terminal_cmd": cmd3,
            "flow_nodes": flow3,
            "visual_payload": _derive_visual_payload(3, r3, repos, cover_headline, cmd3, flow3),
            "shot_direction": dict(DEFAULT_SHOT_DIRECTIONS[3]),
            "narration_text": (
                f"Bloated codebases collapse right here. {intro3}, at {spoken3} stars, "
                "completely free locally, so grab every link in seconds."
            ),
            "accent_color": ACCENT_PALETTE[3],
            "sfx_triggers": [
                {"keyword": "collapse", "sfx_file": "sub_thump.wav", "offset_ms": -80},
                {"keyword": "free", "sfx_file": "mech_click.wav", "offset_ms": -80},
            ],
        },
        {
            "id": "scene_5",
            "is_rehook": False,
            "loop_node": LOOP_NODES[4],
            "visual_archetype": VISUAL_ARCHETYPES[4],
            "target_start_sec": 28.0,
            "rehook_beat_sec": None,
            "repo_name": "Comment REPO",
            "stars": r1["stars"] + r2["stars"] + r3["stars"],
            "license": "DM AUTOMATION",
            "tagline": "Get all 3 GitHub links sent to you",
            "terminal_cmd": cmd4,
            "flow_nodes": flow4,
            "visual_payload": _derive_visual_payload(4, None, repos, cover_headline, cmd4, flow4),
            "shot_direction": dict(DEFAULT_SHOT_DIRECTIONS[4]),
            "narration_text": (
                "Skip searching GitHub manually, comment repo below, and unlock all three links in your DMs."
            ),
            "accent_color": ACCENT_PALETTE[4],
            "sfx_triggers": [
                {"keyword": "comment", "sfx_file": "mech_click.wav", "offset_ms": -80},
                {"keyword": "DMs", "sfx_file": "sub_thump.wav", "offset_ms": -80},
            ],
        },
    ]

    return validate_and_normalize_sheet(
        {
            "title": title,
            "cover_headline": cover_headline,
            "pinned_comment": pinned_comment,
            "platform_copy": platform_copy,
            "scenes": scenes,
        },
        repos=repos,
        source_mode="local-deterministic-fallback",
    )


def get_gemini_model_cascade() -> list[str]:
    """Build prioritized Gemini model cascade with optional GEMINI_MODEL override at index 0."""
    cascade: list[str] = []
    override = os.environ.get("GEMINI_MODEL", "").strip()
    if override:
        cascade.append(override)
    for model_name in GEMINI_MODEL_CASCADE:
        if model_name not in cascade:
            cascade.append(model_name)
    return cascade


def _is_retryable_gemini_error(exc: Exception) -> bool:
    """Return True on temporary 503 UNAVAILABLE or 429 RESOURCE_EXHAUSTED spikes."""
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if code in (429, 503):
        return True
    msg = str(exc).upper()
    return any(
        token in msg
        for token in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED", "RATE LIMIT", "OVERLOADED")
    )


def call_gemini_director(repos: list[dict[str, Any]], api_key: str) -> dict[str, Any]:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    repo_summary = json.dumps(repos, indent=2)
    prompt = f"""
You are the Re-Hook Director for Future Signal AI (YouTube Shorts & Instagram Reels, 1080x1920 @ 30fps).
Turn these 3 trending open-source GitHub repositories into a crisp 30-second vertical script JSON using Open-Close Loop Chaining where every shot is explicitly directed.

REPOSITORIES:
{repo_summary}

STRICT RULES:
1. "title": 45 to 58 characters total, high curiosity/utility, ZERO "..." ellipsis.
2. "cover_headline": 2 to 4 bold uppercase words for the 0.0s cover hook (max 22 chars).
3. "pinned_comment": direct clickable GitHub URLs ("Direct links to today's 3 open-source AI repos:\\n1. https://github.com/...\\n2. https://github.com/...\\n3. https://github.com/...").
4. "platform_copy": object with {{
     "yt_title": <=58 chars (45-58 chars), zero "...",
     "yt_description": 2-3 sentence SEO summary + full clickable https://github.com/<owner>/<repo> URLs for all 3 repos + "#Shorts",
     "yt_tags": array of 12-15 targeted keywords totaling under 450 characters,
     "yt_pinned_comment": direct clickable https://github.com/... links for all 3 repos (do NOT use "Comment REPO" on YouTube),
     "ig_caption": punchy hook + all 3 repos + "Comment REPO" CTA + exactly 5 niche hashtags,
     "encore_alt_caption": alternate high-retention hook caption + "Comment REPO"
   }}.
5. OPEN-CLOSE LOOP CHAINING across "scenes" (exactly 5 scenes with 5 DISTINCT visual_archetype layouts and explicit loop_node labels):
   Every scene MUST close the curiosity loop opened by the previous scene while immediately opening a sharper question for the next scene:
   - scene_1 (target_start_sec: 0.0, is_rehook: true, loop_node: "HOOK", visual_archetype: "kinetic_hook"): ~18-22 words. Hook at 0.0s opening Loop 1 + re-hook tease.
     visual_payload: {{"kind": "kinetic_hook", "kinetic_words": ["WORD1", "WORD2", "WORD3"], "shatter_pills": ["$20/mo Tool", "$29/mo API", "$49/mo Cloud"], "sub_badge": "3 FREE OPEN-SOURCE TOOLS"}}
   - scene_2 (target_start_sec: 9.0, is_rehook: true, loop_node: "REPO 01", visual_archetype: "isometric_demo"): ~16-20 words closing Loop 1 with Repo #1 + opening Loop 2.
     visual_payload: {{"kind": "isometric_demo", "stage_label": "LIVE ...", "prompt_text": "concise command/prompt", "ui_nodes": ["Node A", "Node B", "Node C"], "status_metric": "LICENSE · STARS ★"}}
   - scene_3 (target_start_sec: 16.0, is_rehook: true, loop_node: "REPO 02", visual_archetype: "benchmark_race"): ~16-20 words closing Loop 2 with Repo #2's speed leap + opening Loop 3.
     visual_payload: {{"kind": "benchmark_race", "metric_title": "METRIC TITLE", "baseline_label": "Baseline Stack", "baseline_pct": 28, "baseline_metric_text": "1,400 ms", "repo_label": "owner/repo", "repo_metric_start": 1400, "repo_metric_end": 40, "repo_metric_unit": " ms", "finish_badge": "ZERO LOCK-IN"}}
   - scene_4 (target_start_sec: 24.0, is_rehook: true, loop_node: "REPO 03", visual_archetype: "node_collapse"): ~15-18 words closing Loop 3 with Repo #3 + opening Loop 4.
     visual_payload: {{"kind": "node_collapse", "stage_title": "ARCHITECTURE CORE", "orbit_labels": ["file1.py", ... 12-18 short labels], "core_label": "REPO", "before_value": 142, "after_value": 1.8, "unit": "MB", "result_badge": "100% FREE · MIT"}}
   - scene_5 (target_start_sec: 28.0, is_rehook: false, loop_node: "UNLOCK", visual_archetype: "dm_mockup_cta"): ~10-14 words closing Loop 4 + payoff ending with lowercase "comment repo" in narration_text (while visual_payload keeps "comment_keyword": "REPO").
     visual_payload: {{"kind": "dm_mockup_cta", "account_handle": "@futuresignal.ai", "comment_keyword": "REPO", "dm_sender": "Future Signal AI", "dm_message": "Future Signal AI sent you 3 GitHub links", "dm_repo_list": ["repo1", "repo2", "repo3"]}}
6. Format all spoken star counts >= 1000 into natural speech in narration_text (e.g. 1423 -> "1.4K") while keeping exact integer stars in the "stars" field and HUD badges. ALWAYS write "repo" and "repos" in lowercase in narration_text (never uppercase "REPO") so TTS pronounces them as words; keep "REPO" uppercase in visual_payload and CTA badges.
7. Synthesize each scene's narration_text as ONE continuous natural utterance (NO <break> XML tags; optional [sigh] or [chuckle] expression tags are allowed sparingly). NEVER start any sentence with filler words ("Yeah", "Okay", "So", "Um", "Well", "Basically") or lazy list transitions ("First up", "Next", "Finally"). Never stutter/repeat a repo name twice in a row.
8. Every scene must include:
   - id, is_rehook, loop_node, visual_archetype, visual_payload, target_start_sec, repo_name, stars (integer), tagline (<= 8 words), narration_text, accent_color (hex),
   - terminal_cmd: realistic one-line CLI install/run command specific to that repo (<= 48 chars),
   - flow_nodes: exactly 3 short architecture node labels [string, string, string] (each <= 18 chars),
   - shot_direction: {{
       "camera_move": one of ["snap_push", "whip_left", "whip_right", "dolly_pull", "impact_shake"] (NEVER repeat the same camera_move on consecutive scenes),
       "entry_physics": one of ["anticipation_overshoot", "whip_smear", "slam_settle"],
       "surface_mood": one of ["apple_light", "spotlight_invert", "terminal_dark"] (use "spotlight_invert" on Re-Hook contrast jolt beats like scene_2 and scene_4),
       "focal_target": one of ["header", "terminal", "flow_nodes", "cta"],
       "transition_in": one of ["whip_cut", "zoom_through", "flash_cut"]
     }},
   - sfx_triggers: list of {{keyword, sfx_file, offset_ms}} where keyword appears verbatim in narration_text,
     sfx_file is one of ["whoosh_air.wav", "sub_thump.wav", "mech_click.wav"] (NEVER ding.wav), and offset_ms is -80.

Return ONLY valid JSON matching:
{{
  "title": "...",
  "cover_headline": "...",
  "pinned_comment": "...",
  "platform_copy": {{
    "yt_title": "...",
    "yt_description": "...",
    "yt_tags": ["...", "..."],
    "yt_pinned_comment": "...",
    "ig_caption": "...",
    "encore_alt_caption": "..."
  }},
  "scenes": [...]
}}
""".strip()

    models = get_gemini_model_cascade()
    max_attempts = 1 + len(GEMINI_RETRY_BACKOFFS_SEC)
    last_error: Exception | None = None

    for model_name in models:
        for attempt in range(max_attempts):
            print(
                f"[scout_and_direct] Calling Gemini director model={model_name} "
                f"(attempt {attempt + 1}/{max_attempts})..."
            )
            try:
                resp = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        temperature=0.4,
                    ),
                )
                raw_text = (resp.text or "").strip()
                if not raw_text:
                    raise RuntimeError(f"Gemini model {model_name} returned empty response.")
                if raw_text.startswith("```"):
                    raw_text = re.sub(
                        r"^```(?:json)?\s*|\s*```$",
                        "",
                        raw_text,
                        flags=re.IGNORECASE | re.DOTALL,
                    ).strip()
                payload = json.loads(raw_text)
                return validate_and_normalize_sheet(
                    payload,
                    repos=repos,
                    source_mode=f"gemini:{model_name}",
                )
            except Exception as exc:
                last_error = exc
                if _is_retryable_gemini_error(exc) and attempt < len(GEMINI_RETRY_BACKOFFS_SEC):
                    delay_sec = GEMINI_RETRY_BACKOFFS_SEC[attempt]
                    print(
                        f"[scout_and_direct] Temporary error on {model_name} ({exc}); "
                        f"retrying in {delay_sec}s...",
                        file=sys.stderr,
                    )
                    time.sleep(delay_sec)
                    continue
                print(
                    f"[scout_and_direct] Model {model_name} failed ({exc}); advancing cascade.",
                    file=sys.stderr,
                )
                break

    raise RuntimeError(f"All Gemini director models in cascade {models} failed. Last error: {last_error}")


def _normalize_shot_direction(
    raw_dir: Any,
    idx: int,
    prev_camera_move: str | None,
    is_rehook: bool,
) -> dict[str, str]:
    defaults = DEFAULT_SHOT_DIRECTIONS[idx % len(DEFAULT_SHOT_DIRECTIONS)]
    src = raw_dir if isinstance(raw_dir, dict) else {}

    camera_move = str(src.get("camera_move") or defaults["camera_move"]).strip()
    if camera_move not in CAMERA_MOVES:
        camera_move = defaults["camera_move"]
    if prev_camera_move and camera_move == prev_camera_move:
        for candidate in CAMERA_MOVES:
            if candidate != prev_camera_move:
                camera_move = candidate
                break

    entry_physics = str(src.get("entry_physics") or defaults["entry_physics"]).strip()
    if entry_physics not in ENTRY_PHYSICS:
        entry_physics = defaults["entry_physics"]

    surface_mood = str(src.get("surface_mood") or defaults["surface_mood"]).strip()
    if surface_mood not in SURFACE_MOODS:
        surface_mood = defaults["surface_mood"]
    # Force spotlight_invert dark-mode contrast jolt on Re-Hook repo beats (scenes 2 & 4)
    if is_rehook and idx in (1, 3):
        surface_mood = "spotlight_invert"

    focal_target = str(src.get("focal_target") or defaults["focal_target"]).strip()
    if focal_target not in FOCAL_TARGETS:
        focal_target = defaults["focal_target"]
    if idx == 4:
        focal_target = "cta"
        entry_physics = "slam_settle"

    transition_in = str(src.get("transition_in") or defaults["transition_in"]).strip()
    if transition_in not in TRANSITIONS_IN:
        transition_in = defaults["transition_in"]

    return {
        "camera_move": camera_move,
        "entry_physics": entry_physics,
        "surface_mood": surface_mood,
        "focal_target": focal_target,
        "transition_in": transition_in,
    }


def validate_and_normalize_sheet(
    raw: dict[str, Any],
    repos: list[dict[str, Any]],
    source_mode: str,
) -> dict[str, Any]:
    title = sanitize_title(str(raw.get("title") or "3 Free AI GitHub Repos Replacing Paid Dev Tools"))
    cover_headline = str(raw.get("cover_headline") or "3 FREE AI REPOS").strip().upper()[:24]
    raw_pinned = str(raw.get("pinned_comment") or "").strip()

    raw_scenes = raw.get("scenes")
    if not isinstance(raw_scenes, list) or len(raw_scenes) < 5:
        raise ValueError(f"Expected at least 5 scenes in director sheet, got {type(raw_scenes)}")

    default_starts = [0.0, 9.0, 16.0, 24.0, 28.0]
    default_rehooks = [True, True, True, True, False]
    default_sfx = ["sub_thump.wav", "whoosh_air.wav", "mech_click.wav", "sub_thump.wav", "mech_click.wav"]

    normalized_scenes: list[dict[str, Any]] = []
    prev_camera_move: str | None = None
    for idx, sc in enumerate(raw_scenes[:5]):
        sc = sc if isinstance(sc, dict) else {}
        default_repo = repos[idx - 1] if 1 <= idx <= 3 else None
        repo_name = str(
            sc.get("repo_name")
            or (default_repo["repo_name"] if default_repo else ("Future Signal Radar" if idx == 0 else "Comment REPO"))
        ).strip()
        short_repo = _speakable_repo_name(repo_name)

        narration = strip_banned_starters(str(sc.get("narration_text") or ""))
        narration = _normalize_spoken_stars_in_narration(narration, repos)
        narration = re.sub(r"\bREPOS\b", "repos", narration)
        narration = re.sub(r"\bREPO\b", "repo", narration)
        # Eliminate accidental consecutive repeated repo names (single-word, 2-char, or hyphen/space variants)
        narration = re.sub(
            r"\b([A-Za-z0-9_-]{2,})\s*[:,\-\u2014\u2013]\s*\1\b",
            r"\1",
            narration,
            flags=re.IGNORECASE,
        )
        name_parts = [re.escape(p) for p in re.split(r"[-_\s]+", short_repo) if p]
        if name_parts and len(short_repo) >= 2:
            flex = r"[-_\s]+".join(name_parts)
            narration = re.sub(
                rf"\b({flex})\s*(?:[:,\-\u2014\u2013]\s*|\s+)({flex})\b",
                r"\1",
                narration,
                flags=re.IGNORECASE,
            )
        if idx == 4 and "comment repo" not in narration.lower():
            narration = f"{narration.rstrip('.!?')}. Comment repo right now."
        fallback_stars = default_repo["stars"] if default_repo else sum(r["stars"] for r in repos)
        stars_val = _parse_stars(sc.get("stars"), fallback_stars)
        license_val = str(
            sc.get("license")
            or (default_repo.get("license") if default_repo else ("OPEN SOURCE" if idx == 0 else "DM AUTOMATION"))
        ).strip()
        tagline = str(
            sc.get("tagline")
            or (default_repo["tagline"] if default_repo else "Open-Source AI Developer Tools")
        ).strip()
        accent = str(sc.get("accent_color") or ACCENT_PALETTE[idx % len(ACCENT_PALETTE)]).strip()
        if not re.match(r"^#[0-9A-Fa-f]{6}$", accent):
            accent = ACCENT_PALETTE[idx % len(ACCENT_PALETTE)]

        is_rehook = _parse_bool(sc.get("is_rehook"), default_rehooks[idx])
        shot_dir = _normalize_shot_direction(
            sc.get("shot_direction"),
            idx=idx,
            prev_camera_move=prev_camera_move,
            is_rehook=is_rehook,
        )
        prev_camera_move = shot_dir["camera_move"]

        fallback_cmd, fallback_flow = _derive_scene_terminal_and_flow(idx, default_repo)
        raw_cmd = re.sub(r"\s+", " ", str(sc.get("terminal_cmd") or "")).strip()
        terminal_cmd = raw_cmd if (raw_cmd and len(raw_cmd) <= 48) else fallback_cmd
        raw_flow = sc.get("flow_nodes")
        if (
            isinstance(raw_flow, list)
            and len(raw_flow) == 3
            and all(isinstance(n, str) and n.strip() for n in raw_flow)
        ):
            flow_nodes = [n.strip()[:22] for n in raw_flow]
        else:
            flow_nodes = fallback_flow

        visual_archetype = VISUAL_ARCHETYPES[idx]
        raw_loop_node = str(sc.get("loop_node") or "").strip().upper()[:12]
        loop_node = raw_loop_node or LOOP_NODES[idx]
        visual_payload = _normalize_visual_payload(
            sc.get("visual_payload"),
            idx=idx,
            repo=default_repo,
            repos=repos,
            cover_headline=cover_headline,
            terminal_cmd=terminal_cmd,
            flow_nodes=flow_nodes,
        )

        normalized_scenes.append(
            {
                "id": str(sc.get("id") or f"scene_{idx + 1}"),
                "is_rehook": is_rehook,
                "loop_node": loop_node,
                "visual_archetype": visual_archetype,
                "visual_payload": visual_payload,
                "target_start_sec": float(
                    sc.get("target_start_sec") if sc.get("target_start_sec") is not None else default_starts[idx]
                ),
                "repo_name": repo_name,
                "stars": stars_val,
                "license": license_val,
                "tagline": tagline,
                "terminal_cmd": terminal_cmd,
                "flow_nodes": flow_nodes,
                "shot_direction": shot_dir,
                "narration_text": narration,
                "accent_color": accent,
                "sfx_triggers": normalize_sfx_triggers(
                    sc.get("sfx_triggers"),
                    narration_text=narration,
                    default_sfx=default_sfx[idx],
                ),
            }
        )

    platform_copy = _build_platform_copy(
        raw.get("platform_copy"),
        title=title,
        pinned_comment=raw_pinned,
        repos=repos,
    )
    pinned_comment = platform_copy["yt_pinned_comment"]

    return {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "source_mode": source_mode,
        "title": title,
        "cover_headline": cover_headline,
        "pinned_comment": pinned_comment,
        "platform_copy": platform_copy,
        "repos": repos,
        "scenes": normalized_scenes,
    }


def main() -> int:
    is_ci = _is_ci()
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()

    # Adjustment 1: Fail loudly in CI=true if GEMINI_API_KEY is missing BEFORE doing anything else
    if not gemini_key and is_ci:
        print(
            "FATAL: GEMINI_API_KEY is unset while CI=true. "
            "Refusing to generate fallback content in production.",
            file=sys.stderr,
        )
        return 1

    print("[scout_and_direct] Querying GitHub Search API for trending AI/dev repos...")
    repos = fetch_trending_repos(limit=3)
    for idx, r in enumerate(repos, 1):
        print(f"  #{idx}: {r['repo_name']} ({r['stars']} stars) - {r['tagline']}")

    if gemini_key:
        sheet = call_gemini_director(repos, gemini_key)
    else:
        print(
            "[scout_and_direct] GEMINI_API_KEY unset locally (CI != true); "
            "using deterministic local fallback director sheet."
        )
        sheet = build_deterministic_director_sheet(repos)

    WORK_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(sheet, indent=2), encoding="utf-8")
    print(f"[scout_and_direct] Wrote {OUTPUT_PATH} (mode={sheet['source_mode']}, title_len={len(sheet['title'])})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

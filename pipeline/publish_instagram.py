#!/usr/bin/env python3
"""
Module 5B: Instagram Reels Publisher (pipeline/publish_instagram.py)
Publishes rendered MP4 directly to Instagram Reels via Meta Graph API v21.0
resumable upload using IG_CH01_USER_ID and IG_CH01_ACCESS_TOKEN.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

import requests

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_VIDEO = ROOT_DIR / "out" / "daily_short.mp4"
TIMELINE_PATH = ROOT_DIR / "work" / "timeline.json"
DIRECTOR_PATH = ROOT_DIR / "work" / "director_sheet.json"

GRAPH_BASE = "https://graph.facebook.com/v21.0"


def _load_caption() -> str:
    source = TIMELINE_PATH if TIMELINE_PATH.exists() else DIRECTOR_PATH
    if not source.exists():
        raise FileNotFoundError(f"Missing {TIMELINE_PATH} and {DIRECTOR_PATH}")
    data: dict[str, Any] = json.loads(source.read_text(encoding="utf-8"))
    platform_copy = data.get("platform_copy") if isinstance(data.get("platform_copy"), dict) else {}
    ig_caption = str(platform_copy.get("ig_caption") or "").strip()
    if ig_caption:
        return ig_caption
    title = str(data["title"]).strip()
    pinned = str(data["pinned_comment"]).strip()
    return (
        f"{title}\n\n"
        f"{pinned}\n\n"
        "#AI #OpenSource #GitHub #TechReels #FutureSignalAI"
    )


def _raise_for_graph_error(resp: requests.Response, stage: str) -> None:
    if not resp.ok:
        raise RuntimeError(
            f"[publish_instagram] {stage} failed ({resp.status_code}): {resp.text}"
        )


def publish_instagram(
    video_path: Path,
    strict: bool = False,
    cover_url: str | None = None,
) -> int:
    if not video_path.exists():
        print(f"FATAL: Video not found at {video_path}", file=sys.stderr)
        return 1

    ig_user_id = os.environ.get("IG_CH01_USER_ID", "").strip()
    access_token = os.environ.get("IG_CH01_ACCESS_TOKEN", "").strip()
    if not (ig_user_id and access_token):
        msg = "[publish_instagram] IG_CH01_USER_ID / IG_CH01_ACCESS_TOKEN not configured."
        if strict:
            print(f"FATAL: {msg}", file=sys.stderr)
            return 1
        print(f"{msg} Skipping Reels publish.")
        return 0

    caption = _load_caption()
    file_size = video_path.stat().st_size
    resolved_cover_url = (
        cover_url if cover_url is not None else os.environ.get("IG_COVER_URL", "")
    ).strip()

    # 1. Create resumable Reels container
    container_payload: dict[str, str] = {
        "media_type": "REELS",
        "upload_type": "resumable",
        "caption": caption,
        "share_to_feed": "true",
        "access_token": access_token,
    }
    if resolved_cover_url:
        container_payload["cover_url"] = resolved_cover_url

    init_resp = requests.post(
        f"{GRAPH_BASE}/{ig_user_id}/media",
        data=container_payload,
        timeout=30,
    )
    _raise_for_graph_error(init_resp, "create Reels container")
    init_data = init_resp.json()
    container_id = init_data["id"]
    upload_uri = init_data.get("uri") or f"https://rupload.facebook.com/ig-api-upload/v21.0/{container_id}"
    print(f"[publish_instagram] Created Reels container id={container_id}")

    # 2. Upload MP4 bytes via Meta resumable endpoint
    with video_path.open("rb") as fh:
        video_bytes = fh.read()

    up_resp = requests.post(
        upload_uri,
        headers={
            "Authorization": f"OAuth {access_token}",
            "offset": "0",
            "file_size": str(file_size),
            "Content-Type": "application/octet-stream",
        },
        data=video_bytes,
        timeout=180,
    )
    _raise_for_graph_error(up_resp, "resumable rupload")
    print(f"[publish_instagram] Uploaded {file_size} bytes to Meta rupload")

    # 3. Poll container status until FINISHED
    for attempt in range(30):
        status_resp = requests.get(
            f"{GRAPH_BASE}/{container_id}",
            params={
                "fields": "status_code,status",
                "access_token": access_token,
            },
            timeout=20,
        )
        _raise_for_graph_error(status_resp, "poll container status")
        status_data = status_resp.json()
        code = status_data.get("status_code")
        print(f"[publish_instagram] Container poll #{attempt + 1}: status_code={code}")
        if code == "FINISHED":
            break
        if code in {"ERROR", "EXPIRED"}:
            raise RuntimeError(f"Instagram Reels processing failed: {status_data}")
        time.sleep(5)
    else:
        raise TimeoutError(f"Timed out waiting for Instagram container {container_id} to finish.")

    # 4. Publish container
    pub_resp = requests.post(
        f"{GRAPH_BASE}/{ig_user_id}/media_publish",
        data={
            "creation_id": container_id,
            "access_token": access_token,
        },
        timeout=30,
    )
    _raise_for_graph_error(pub_resp, "media_publish")
    media_id = pub_resp.json().get("id")
    print(f"[publish_instagram] Published Instagram Reel media_id={media_id}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Publish Reel to Instagram via Meta Graph API.")
    parser.add_argument("--video", type=Path, default=DEFAULT_VIDEO)
    parser.add_argument("--cover-url", type=str, default=None, help="Optional public URL of out/cover.png.")
    parser.add_argument("--strict", action="store_true", help="Fail if IG_CH01_* secrets are missing.")
    args = parser.parse_args()
    return publish_instagram(args.video, strict=args.strict, cover_url=args.cover_url)


if __name__ == "__main__":
    raise SystemExit(main())

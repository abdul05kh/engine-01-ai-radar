#!/usr/bin/env python3
"""
Module 5A: YouTube Shorts Publisher (pipeline/publish_youtube.py)
Uploads rendered MP4 via YouTube Data API v3 using YT_ACC1_* secrets
and posts the pinned_comment from work/timeline.json.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_VIDEO = ROOT_DIR / "out" / "daily_short.mp4"
DEFAULT_COVER = ROOT_DIR / "out" / "cover.png"
TIMELINE_PATH = ROOT_DIR / "work" / "timeline.json"
DIRECTOR_PATH = ROOT_DIR / "work" / "director_sheet.json"

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]


def _load_metadata() -> dict[str, Any]:
    source = TIMELINE_PATH if TIMELINE_PATH.exists() else DIRECTOR_PATH
    if not source.exists():
        raise FileNotFoundError(f"Missing {TIMELINE_PATH} and {DIRECTOR_PATH}")
    data: dict[str, Any] = json.loads(source.read_text(encoding="utf-8"))
    platform_copy = data.get("platform_copy") if isinstance(data.get("platform_copy"), dict) else {}

    title = str(platform_copy.get("yt_title") or data["title"]).strip()
    pinned_comment = str(platform_copy.get("yt_pinned_comment") or data["pinned_comment"]).strip()
    description = str(
        platform_copy.get("yt_description")
        or f"{title}\n\n{pinned_comment}\n\n#Shorts #AI #OpenSource #GitHub #FutureSignalAI"
    ).strip()

    raw_tags = platform_copy.get("yt_tags")
    if isinstance(raw_tags, list) and raw_tags:
        tags = [str(t).strip() for t in raw_tags if str(t).strip()]
    else:
        tags = ["AI", "GitHub", "Open Source", "Coding", "Shorts", "Future Signal AI"]

    return {
        "title": title,
        "description": description,
        "tags": tags,
        "pinned_comment": pinned_comment,
    }


def _build_credentials() -> Credentials | None:
    token_json = os.environ.get("YT_ACC1_TOKEN_JSON", "").strip()
    if token_json:
        info = json.loads(token_json)
        creds = Credentials.from_authorized_user_info(info, scopes=SCOPES)
    else:
        client_id = os.environ.get("YT_ACC1_CLIENT_ID", "").strip()
        client_secret = os.environ.get("YT_ACC1_CLIENT_SECRET", "").strip()
        refresh_token = os.environ.get("YT_ACC1_REFRESH_TOKEN", "").strip()
        if not (client_id and client_secret and refresh_token):
            return None
        creds = Credentials(
            token=None,
            refresh_token=refresh_token,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=client_id,
            client_secret=client_secret,
            scopes=SCOPES,
        )

    if not creds.valid:
        creds.refresh(Request())
    return creds


def publish_youtube(
    video_path: Path,
    strict: bool = False,
    cover_path: Path | None = DEFAULT_COVER,
) -> int:
    if not video_path.exists():
        print(f"FATAL: Video not found at {video_path}", file=sys.stderr)
        return 1

    creds = _build_credentials()
    if creds is None:
        msg = (
            "[publish_youtube] YT_ACC1_* secrets not configured "
            "(need YT_ACC1_CLIENT_ID/CLIENT_SECRET/REFRESH_TOKEN or YT_ACC1_TOKEN_JSON)."
        )
        if strict:
            print(f"FATAL: {msg}", file=sys.stderr)
            return 1
        print(f"{msg} Skipping upload.")
        return 0

    meta = _load_metadata()
    title = meta["title"]
    description = meta["description"]
    tags = meta["tags"]
    pinned_comment = meta["pinned_comment"]
    privacy = os.environ.get("YT_PRIVACY_STATUS", "public").strip() or "public"

    youtube = build("youtube", "v3", credentials=creds)
    body = {
        "snippet": {
            "title": title[:100],
            "description": description,
            "tags": tags,
            "categoryId": "28",  # Science & Technology
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": False,
        },
    }

    media = MediaFileUpload(str(video_path), mimetype="video/mp4", chunksize=4 * 1024 * 1024, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"[publish_youtube] Upload progress: {int(status.progress() * 100)}%")

    video_id = response["id"]
    print(f"[publish_youtube] Uploaded YouTube Short: https://youtube.com/shorts/{video_id}")

    if cover_path is not None and cover_path.exists():
        try:
            thumb_media = MediaFileUpload(str(cover_path), mimetype="image/png")
            youtube.thumbnails().set(videoId=video_id, media_body=thumb_media).execute()
            print(f"[publish_youtube] Attached custom thumbnail from {cover_path}")
        except HttpError as exc:
            status_code = getattr(getattr(exc, "resp", None), "status", None)
            if status_code == 403:
                print(
                    f"[publish_youtube] Thumbnail attachment skipped (HTTP 403 - phone verification may be pending): {exc}",
                    file=sys.stderr,
                )
            else:
                raise

    # Post creator top-level comment (YouTube Data API v3 has no separate pin boolean;
    # creator comment appears at top and is ready for pinned_comment workflow).
    comment_resp = (
        youtube.commentThreads()
        .insert(
            part="snippet",
            body={
                "snippet": {
                    "videoId": video_id,
                    "topLevelComment": {"snippet": {"textOriginal": pinned_comment}},
                }
            },
        )
        .execute()
    )
    print(f"[publish_youtube] Posted pinned_comment thread id={comment_resp.get('id')}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Upload Short to YouTube and post pinned_comment.")
    parser.add_argument("--video", type=Path, default=DEFAULT_VIDEO)
    parser.add_argument("--cover", type=Path, default=DEFAULT_COVER)
    parser.add_argument("--strict", action="store_true", help="Fail if YT_ACC1_* secrets are missing.")
    args = parser.parse_args()
    return publish_youtube(args.video, strict=args.strict, cover_path=args.cover)


if __name__ == "__main__":
    raise SystemExit(main())

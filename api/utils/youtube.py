"""
YouTube URL Validation and Metadata Extraction
File: api/utils/youtube.py

Validates and normalises YouTube URLs submitted by vendors.
Never trusts frontend embed input — always re-derives embed_url from extracted ID.
"""

import re
from urllib.parse import urlparse, parse_qs
from typing import Optional


# Regex patterns to extract 11-char YouTube video ID from various URL formats
_YOUTUBE_PATTERNS = [
    # Standard watch URL: youtube.com/watch?v=VIDEO_ID
    r"(?:youtube\.com/watch\?(?:[^&]*&)*v=)([A-Za-z0-9_-]{11})",
    # Short URL: youtu.be/VIDEO_ID
    r"(?:youtu\.be/)([A-Za-z0-9_-]{11})",
    # Shorts: youtube.com/shorts/VIDEO_ID
    r"(?:youtube\.com/shorts/)([A-Za-z0-9_-]{11})",
    # Embed URL (in case vendor pastes an embed link): youtube.com/embed/VIDEO_ID
    r"(?:youtube\.com/embed/)([A-Za-z0-9_-]{11})",
]

# Valid YouTube hostnames
_YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "youtu.be",
    "www.youtu.be",
}


def extract_youtube_id(url: str) -> str:
    """
    Extract and return the 11-character YouTube video ID from a URL.

    Accepts:
      https://www.youtube.com/watch?v=VIDEO_ID
      https://youtube.com/watch?v=VIDEO_ID
      https://youtu.be/VIDEO_ID
      https://www.youtube.com/shorts/VIDEO_ID
      https://m.youtube.com/watch?v=VIDEO_ID
      https://www.youtube.com/embed/VIDEO_ID

    Raises:
      ValueError: if the URL is not a valid YouTube URL or video ID cannot be extracted.
    """
    if not url or not isinstance(url, str):
        raise ValueError("URL must be a non-empty string.")

    url = url.strip()

    # Scheme check
    parsed = urlparse(url)
    if parsed.scheme not in ("https", "http"):
        raise ValueError("YouTube URL must use http or https.")

    # Hostname check
    if parsed.netloc not in _YOUTUBE_HOSTS:
        raise ValueError(
            f"URL hostname '{parsed.netloc}' is not a recognised YouTube domain."
        )

    # Try each pattern in order
    for pattern in _YOUTUBE_PATTERNS:
        m = re.search(pattern, url)
        if m:
            video_id = m.group(1)
            if len(video_id) == 11:
                return video_id

    raise ValueError(
        "Could not extract a valid YouTube video ID from the provided URL. "
        "Accepted formats: youtube.com/watch?v=ID, youtu.be/ID, youtube.com/shorts/ID"
    )


def build_video_metadata(original_url: str) -> dict:
    """
    Validate a YouTube URL and return a dict of normalised metadata
    safe for storage and public embedding.

    Returns:
      {
        "video_id":      str,   # 11-char YouTube ID
        "canonical_url": str,   # https://www.youtube.com/watch?v=ID
        "embed_url":     str,   # https://www.youtube.com/embed/ID
        "thumbnail_url": str,   # https://img.youtube.com/vi/ID/hqdefault.jpg
        "platform":      str,   # "youtube"
      }

    Raises:
      ValueError: on any validation failure.
    """
    video_id = extract_youtube_id(original_url)

    return {
        "video_id": video_id,
        "canonical_url": f"https://www.youtube.com/watch?v={video_id}",
        "embed_url": f"https://www.youtube.com/embed/{video_id}",
        "thumbnail_url": f"https://img.youtube.com/vi/{video_id}/hqdefault.jpg",
        "platform": "youtube",
    }


def validate_youtube_url(url: str) -> Optional[str]:
    """
    Return the normalised canonical URL if valid, else raise ValueError.
    Convenience wrapper for Pydantic validators.
    """
    meta = build_video_metadata(url)
    return meta["canonical_url"]

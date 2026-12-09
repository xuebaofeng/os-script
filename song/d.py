import os
import re
import subprocess
import sys
from pathlib import Path

from utils import build_local_index, already_exists

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

SONGS_FILE     = r"tbd.txt"
DOWNLOAD_DIR   = r"C:\BaiduNetdiskDownload"
ARCHIVE_FILE   = os.path.join(DOWNLOAD_DIR, "downloaded.txt")
LOCAL_LIBRARY  = r"C:\shared\media\CloudMusic"

SUPPORTED_EXTS = {".opus", ".mp3", ".m4a", ".flac", ".ogg"}

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def sanitize_filename(name):
    for c in '<>:"/\\|?*':
        name = name.replace(c, "")
    return name


def find_downloaded_file(download_dir, safe_name):
    """Return the Path of the file yt-dlp wrote for safe_name, or None."""
    base = Path(download_dir)
    for ext in SUPPORTED_EXTS:
        candidate = base / f"{safe_name}{ext}"
        if candidate.exists():
            return candidate
    return None


def post_process(path):
    """Run loudness normalization then lyrics embedding on a single file."""
    # Import here so the script works even without music_processor installed.
    try:
        from music_processor import normalize_audio, process_file
    except ImportError:
        print("[WARN] music_processor not found; skipping post-processing.")
        return

    print(f"  [NORM ] {path.name}")
    try:
        normalize_audio(path)
    except Exception as exc:
        print(f"  [NORM FAIL] {exc}")

    print(f"  [LYRICS] {path.name}")
    result = process_file(path, overwrite=False, normalize=False, check_lyrics=True)
    print(f"  [LYRICS] {result}")

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

print("Scanning local library...")
local_flat, local_entries = build_local_index(LOCAL_LIBRARY)
print(f"  {len(local_entries)} tracks indexed.\n")

with open(SONGS_FILE, "r", encoding="utf-8") as f:
    songs = [line.strip() for line in f if line.strip()]

for song in songs:
    # Strip accidental .opus suffix from song list entries
    song_base = re.sub(r"\.opus$", "", song, flags=re.IGNORECASE).strip()

    if already_exists(song_base, local_flat, local_entries):
        print(f"[SKIP] Already in local library: {song_base}")
        continue

    safe_name   = sanitize_filename(song_base)
    output_path = os.path.join(DOWNLOAD_DIR, f"{safe_name}.%(ext)s")

    # Prefer clean/official versions; ytsearch5 gives the filter room to skip bad hits
    search_url = f"ytsearch5:{song_base} clean official audio"

    base_cmd = [
        "yt-dlp",
        "--js-runtimes", "node",
        "--extractor-args", "youtube:player_client=web_creator",
        "-x", "--audio-format", "opus", "--audio-quality", "0",
        "--no-overwrites",
        "--download-archive", ARCHIVE_FILE,
        "--embed-metadata",
        "--output", output_path,
        "--playlist-items", "1-3",
    ]

    match_filter = (
        "duration <= 600"
        " & title !*= 'live'"
        " & title !*= 'Live'"
        " & title !*= 'concert'"
        " & title !*= 'Concert'"
        " & title !*= 'MTV'"
        " & title !*= 'performance'"
        " & title !*= 'Performance'"
        " & title !*= 'acoustic'"
        " & title !*= 'Acoustic'"
        " & title !*= 'explicit'"
        " & title !*= 'Explicit'"
        " & title !*= '现场'"
    )

    cmd = base_cmd + ["--match-filter", match_filter, search_url]

    print(f"[DL] {song_base}")
    result = subprocess.run(cmd)

    # If nothing passed the filter (exit 101 or file still absent), retry without filter
    if result.returncode != 0 or find_downloaded_file(DOWNLOAD_DIR, safe_name) is None:
        already = find_downloaded_file(DOWNLOAD_DIR, safe_name)
        if already is None:
            print(f"  [RETRY] No match passed filter, retrying without restrictions...")
            # Expand search pool to 10 and drop all title/duration filters
            fallback_url = f"ytsearch10:{song_base} official audio"
            cmd_fallback = base_cmd + [fallback_url]
            result = subprocess.run(cmd_fallback)

    if result.returncode == 0:
        downloaded = find_downloaded_file(DOWNLOAD_DIR, safe_name)
        if downloaded:
            post_process(downloaded)
        else:
            print(f"  [WARN] Downloaded file not found for post-processing: {safe_name}")

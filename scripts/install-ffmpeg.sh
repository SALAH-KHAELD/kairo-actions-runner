#!/usr/bin/env bash
# Install ffmpeg into ~/.cache/kairo/ffmpeg/bin so the next run can restore it
# from the Actions cache instead of spending 40 seconds in apt.
#
# A static build is fetched only when the cache misses. If that download fails
# for any reason, this falls back to Ubuntu's own package, which is slower but
# always available.
#
# Set FFMPEG_URL to pin a build, and FFMPEG_SHA256 to pin its bytes. Pinning the
# hash is worth the minute it takes once: it is the difference between running a
# known binary and running whatever the URL returns today.
set -eu

CACHE="${HOME}/.cache/kairo/ffmpeg"
BIN_DIR="${CACHE}/bin"
BIN="${BIN_DIR}/ffmpeg"
URL="${FFMPEG_URL:-https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-amd64-static.tar.xz}"
SHA256="${FFMPEG_SHA256:-}"

if [ -x "$BIN" ]; then
  echo "ffmpeg: already in the cache"
  "$BIN" -version | head -n 1
  exit 0
fi

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

fetch_static() {
  echo "ffmpeg: downloading the static build"
  curl -fsSL --retry 3 --max-time 300 -o "$tmp/ffmpeg.tar.xz" "$URL"

  if [ -n "$SHA256" ]; then
    actual="$(sha256sum "$tmp/ffmpeg.tar.xz" | cut -d' ' -f1)"
    if [ "$actual" != "$SHA256" ]; then
      echo "ffmpeg: sha256 mismatch (expected $SHA256, got $actual)"
      return 1
    fi
    echo "ffmpeg: sha256 verified"
  else
    echo "ffmpeg: no FFMPEG_SHA256 set, skipping the hash check"
  fi

  tar -xJf "$tmp/ffmpeg.tar.xz" -C "$tmp"
  src="$(find "$tmp" -maxdepth 2 -type f -name ffmpeg | head -n 1)"
  if [ -z "$src" ]; then
    echo "ffmpeg: the archive did not contain an ffmpeg binary"
    return 1
  fi
  mkdir -p "$BIN_DIR"
  install -m 0755 "$src" "$BIN"
  probe="$(dirname "$src")/ffprobe"
  if [ -f "$probe" ]; then
    install -m 0755 "$probe" "${BIN_DIR}/ffprobe"
  fi
  "$BIN" -version | head -n 1
}

if fetch_static; then
  echo "ffmpeg: static build cached at $BIN_DIR"
  exit 0
fi

echo "ffmpeg: static build failed, falling back to apt"
sudo apt-get update -qq
sudo apt-get install -y --no-install-recommends ffmpeg
ffmpeg -version | head -n 1
echo "ffmpeg: installed from apt (not cached; the next run will try the download again)"

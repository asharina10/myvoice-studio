#!/usr/bin/env bash
# Render Build Script for MyVoice Studio
set -o errexit

echo "==> Upgrading pip..."
pip install --upgrade pip

echo "==> Installing Python dependencies..."
pip install -r requirements.txt

# Install static FFmpeg on Linux container if not available in system
if ! command -v ffmpeg &> /dev/null; then
  echo "==> Installing static FFmpeg binary..."
  mkdir -p bin
  curl -L https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-amd64-static.tar.xz | tar -xJ --strip-components=1 -C bin/
  chmod +x bin/ffmpeg bin/ffprobe || true
  export PATH="$PWD/bin:$PATH"
  echo "==> Static FFmpeg installed successfully."
fi

echo "==> Build complete!"

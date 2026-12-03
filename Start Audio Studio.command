#!/bin/sh
# Double-click in Finder or run this file with sh on Linux.
set -eu
cd "$(dirname "$0")"
if [ -n "${AUDIO_PY:-}" ]; then exec "$AUDIO_PY" -B start_studio.py "$@"; fi
if [ -r "$HOME/.conda/environments.txt" ]; then
  while IFS= read -r env_root || [ -n "$env_root" ]; do
    case "$env_root" in */audio-profile27)
      if [ -x "$env_root/bin/python" ]; then exec "$env_root/bin/python" -B start_studio.py "$@"; fi ;;
    esac
  done < "$HOME/.conda/environments.txt"
fi
for base in "${CONDA_PREFIX:-/nonexistent}" "$HOME/miniforge3" "$HOME/miniconda3" "$HOME/anaconda3" /opt/miniforge3 /opt/anaconda3 /opt/homebrew/Caskroom/miniforge/base; do
  if [ -x "$base/envs/audio-profile27/bin/python" ]; then exec "$base/envs/audio-profile27/bin/python" -B start_studio.py "$@"; fi
  if [ -x "$base/bin/python" ]; then exec "$base/bin/python" -B start_studio.py "$@"; fi
done
if command -v python3 >/dev/null 2>&1; then exec python3 -B start_studio.py "$@"; fi
echo '请先按项目 README 安装 Miniforge，再执行 conda env create -f environment.yml。' >&2
exit 1

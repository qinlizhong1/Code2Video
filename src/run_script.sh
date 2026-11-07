#!/usr/bin/env sh
set -eu

# Script-driven generation: the narration script is the authoritative input.
# Usage: sh run_script.sh <script.json> [FOLDER_PREFIX] [ENGINE] [extra agent.py args...]
#   ENGINE: manim(默认)| blender
# Change PREFIX (or the script content implies new prefix) after editing the script.

PY=python3
ENTRY=agent.py

SCRIPT="${1:?usage: sh run_script.sh <script.json> [FOLDER_PREFIX] [ENGINE]}"
PREFIX="${2:-SCRIPT}"
ENGINE="${3:-manim}"
shift 3 2>/dev/null || shift 2 2>/dev/null || shift 1

exec "$PY" "$ENTRY" \
  --API claude \
  --engine "$ENGINE" \
  --folder_prefix "$PREFIX" \
  --script_file "$SCRIPT" \
  --use_feedback \
  --no_assets \
  --max_code_token_length 10000 \
  --max_fix_bug_tries 10 \
  --max_regenerate_tries 10 \
  --max_feedback_gen_code_tries 3 \
  --max_mllm_fix_bugs_tries 3 \
  --feedback_rounds 2 \
  --parallel \
  "$@"

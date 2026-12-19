#!/usr/bin/env bash
# Run the robot brain on this machine, without Docker: creates the virtual environment,
# installs what is missing, checks the models and starts it.
#   ./RUN.local.sh                 -> VARIANT from .env (default canuseeme, the talking one)
#   ./RUN.local.sh --mini          -> canuseeme_mini (silent)
#   ./RUN.local.sh --install-only  -> only create the venv and install the packages
#   ./RUN.local.sh -y              -> install and download without asking
#   ./RUN.local.sh --no-install    -> never install or download anything, only check
#   ./RUN.local.sh -- --log-level DEBUG   -> anything after -- goes to the app
# Reads .env. On macOS the LLM runs on the GPU (Metal) unless CANUSEEME__LLM__GPU_LAYERS is set.
# robot.adapter is mock by default: the robot's orders are only logged.
set -euo pipefail
cd "$(dirname "$0")"
. scripts/lib.sh
load_env

ASSUME_YES=false
INSTALL=true
INSTALL_ONLY=false
APP_ARGS=()

while [ $# -gt 0 ]; do
  case "$1" in
    --mini) VARIANT=canuseeme_mini ;;
    --variant) VARIANT="$2"; shift ;;
    --install-only) INSTALL_ONLY=true ;;
    -y|--yes) ASSUME_YES=true ;;
    --no-install) INSTALL=false ;;
    --) shift; APP_ARGS=("$@"); break ;;
    -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
    *) die "unknown option: $1 (see ./RUN.local.sh --help)" ;;
  esac
  shift
done

variant_defaults
PYTHON="${PYTHON:-python3}"
VENV_DIR="${VENV_DIR:-.venv}"
if [ "$VARIANT" = canuseeme_mini ]; then EXTRAS=mini; COMMAND=canuseeme-mini; else EXTRAS=normal; COMMAND=canuseeme; fi
export CANUSEEME_CONFIG="${CANUSEEME_CONFIG:-config/$VARIANT.yaml}"
[ -f "$CANUSEEME_CONFIG" ] || die "config file not found: $CANUSEEME_CONFIG (CANUSEEME_CONFIG)"

# --- Python 3.10+ and the virtual environment ---
command -v "$PYTHON" >/dev/null 2>&1 || die "$PYTHON not found. Install Python 3.10 or newer, or set PYTHON=..."
"$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 10))' \
  || die "Python 3.10 or newer is required (found $("$PYTHON" --version 2>&1))"

if [ ! -x "$VENV_DIR/bin/python" ]; then
  $INSTALL || die "no virtual environment in $VENV_DIR. Run without --no-install."
  info "Creating the virtual environment in $VENV_DIR"
  "$PYTHON" -m venv "$VENV_DIR"
fi
VENV_PYTHON="$VENV_DIR/bin/python"

# Reinstall when pyproject.toml changed since the last install of these extras.
STAMP="$VENV_DIR/.installed-$EXTRAS"
if [ ! -f "$STAMP" ] || [ pyproject.toml -nt "$STAMP" ]; then
  $INSTALL || die "packages for $VARIANT are not installed. Run without --no-install."
  info "Installing canuseeme[$EXTRAS,dev] (llama.cpp and whisper.cpp compile once, it takes a few minutes)"
  if [ "$(uname -s)" = Darwin ]; then
    export CMAKE_ARGS="${CMAKE_ARGS:--DGGML_METAL=on}"
  fi
  "$VENV_PYTHON" -m pip install --quiet --upgrade pip
  "$VENV_PYTHON" -m pip install -e ".[$EXTRAS,dev]"
  touch "$STAMP"
fi
# Find src/ without the editable install's .pth file: iCloud (Desktop & Documents sync)
# flags .venv as hidden again and again, and Python 3.13+ skips hidden .pth files.
export PYTHONPATH="$PWD/src${PYTHONPATH:+:$PYTHONPATH}"
if $INSTALL_ONLY; then
  info "Installed. Start it with ./RUN.local.sh$([ "$VARIANT" = canuseeme_mini ] && echo ' --mini')"
  exit 0
fi

# --- Context ---
if [ ! -f context/context.txt ] && [ -f context/context.example.txt ]; then
  cp context/context.example.txt context/context.txt
  info "Created context/context.txt from the example: edit it with your robot's information"
fi
mkdir -p data

# --- GPU on macOS ---
if [ "$(uname -s)" = Darwin ]; then
  export CANUSEEME__LLM__GPU_LAYERS="${CANUSEEME__LLM__GPU_LAYERS:--1}"
fi

# --- Models ---
missing="$("$VENV_PYTHON" scripts/check_models.py --config "$CANUSEEME_CONFIG")"
if [ -n "$missing" ] && grep -qv '^vision.objects.model_path ' <<<"$missing"; then
  printf 'Missing models:\n%s\n' "$(sed 's/^/  /' <<<"$missing")"
  $INSTALL || die "models missing. Run ./scripts/download_models.sh ${EXTRAS}"
  confirm "Download them now with ./scripts/download_models.sh $EXTRAS?" || die "models missing."
  ./scripts/download_models.sh "$EXTRAS"
  missing="$("$VENV_PYTHON" scripts/check_models.py --config "$CANUSEEME_CONFIG")"
fi
if grep -q '^vision.objects.model_path ' <<<"$missing"; then
  # YOLO can't be downloaded ready-made (it must be exported, see download_models.sh).
  warn "no object detector ($(grep '^vision.objects.model_path ' <<<"$missing" | cut -d' ' -f2-)): running without objects."
  warn "export yolo11n.onnx to enable them, or set CANUSEEME__VISION__OBJECTS__ENABLED=false to hide this."
  export CANUSEEME__VISION__OBJECTS__ENABLED=false
  missing="$(grep -v '^vision.objects.model_path ' <<<"$missing" || true)"
fi
[ -z "$missing" ] || die "still missing: $missing"

info "Starting $COMMAND (config: $CANUSEEME_CONFIG, context: context/context.txt). Ctrl+C to stop."
exec "$VENV_DIR/bin/$COMMAND" "${APP_ARGS[@]+"${APP_ARGS[@]}"}"

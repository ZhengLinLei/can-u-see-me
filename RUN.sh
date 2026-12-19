#!/usr/bin/env bash
# Start the container (build it first with ./BUILD.sh). Meant for the robot's board (Linux).
#   ./RUN.sh            -> detached, restarts on boot (logs: ./RUN.sh --logs)
#   ./RUN.sh --mini     -> canuseeme_mini
#   ./RUN.sh -f         -> foreground
#   ./RUN.sh --logs     -> follow the logs
#   ./RUN.sh --stop     -> stop and remove the container
# Mounted from this folder: config/ and models/ (read-only), context/ (read-only, reloaded on
# change) and data/ (the robot's memory). CANUSEEME* variables from .env go into the container.
set -euo pipefail
cd "$(dirname "$0")"
. scripts/lib.sh
load_env

MODE=(-d --restart unless-stopped)
ACTION=run

while [ $# -gt 0 ]; do
  case "$1" in
    --mini) VARIANT=canuseeme_mini ;;
    --variant) VARIANT="$2"; shift ;;
    -f|--foreground) MODE=(--rm -it) ;;
    --logs) ACTION=logs ;;
    --stop) ACTION=stop ;;
    -h|--help) sed -n '2,9p' "$0"; exit 0 ;;
    *) die "unknown option: $1 (see ./RUN.sh --help)" ;;
  esac
  shift
done

variant_defaults
command -v docker >/dev/null 2>&1 || die "docker is not installed"

case "$ACTION" in
  logs) exec docker logs -f "$CONTAINER_NAME" ;;
  stop) docker rm -f "$CONTAINER_NAME" >/dev/null 2>&1 && info "Stopped $CONTAINER_NAME" || info "$CONTAINER_NAME is not running"; exit 0 ;;
esac

docker image inspect "$IMAGE_NAME:$IMAGE_TAG" >/dev/null 2>&1 \
  || die "image $IMAGE_NAME:$IMAGE_TAG does not exist. Run ./BUILD.sh$([ "$VARIANT" = canuseeme_mini ] && echo ' --mini') first."

mkdir -p data context
if [ ! -f context/context.txt ] && [ -f context/context.example.txt ]; then
  cp context/context.example.txt context/context.txt
  info "Created context/context.txt from the example: edit it with your robot's information"
fi

DEVICES=()
for device in "${CAMERA_DEVICE:-/dev/video0}" "${SOUND_DEVICE:-/dev/snd}"; do
  if [ -e "$device" ]; then
    DEVICES+=(--device "$device:$device")
  else
    warn "$device not found on this machine, the container runs without it"
  fi
done

ENV_ARGS=()
while IFS= read -r name; do
  # The image picks config/<VARIANT>.yaml; an empty value would hide that default.
  [ "$name" = CANUSEEME_CONFIG ] && [ -z "$CANUSEEME_CONFIG" ] && continue
  ENV_ARGS+=(-e "$name")
done < <(canuseeme_env_names)
if [ "$VARIANT" = canuseeme_mini ]; then MEM_LIMIT="${MEM_LIMIT:-1536m}"; else MEM_LIMIT="${MEM_LIMIT:-3g}"; fi

# Remove the previous container, retrying until Docker releases the name.
for _ in $(seq 1 30); do
  docker container inspect "$CONTAINER_NAME" >/dev/null 2>&1 || break
  docker rm -f "$CONTAINER_NAME" >/dev/null 2>&1 || true
  sleep 1
done

docker run "${MODE[@]}" \
  --name "$CONTAINER_NAME" \
  --network host \
  "${DEVICES[@]+"${DEVICES[@]}"}" \
  --group-add audio --group-add video \
  --memory "$MEM_LIMIT" \
  "${ENV_ARGS[@]+"${ENV_ARGS[@]}"}" \
  -v "$PWD/config:/app/config:ro" \
  -v "$PWD/models:/app/models:ro" \
  -v "$PWD/context:/app/context:ro" \
  -v "$PWD/data:/app/data" \
  --security-opt no-new-privileges:true \
  "$IMAGE_NAME:$IMAGE_TAG"

[ "${MODE[0]}" = -d ] && info "$CONTAINER_NAME started (logs: ./RUN.sh --logs, stop: ./RUN.sh --stop)"
exit 0

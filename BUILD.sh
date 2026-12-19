#!/usr/bin/env bash
# Build the Docker image.
#   ./BUILD.sh                     -> VARIANT from .env (default canuseeme)
#   ./BUILD.sh --mini              -> canuseeme_mini
#   ./BUILD.sh --ros               -> on ROS 2 Jazzy (for robot.adapter: ros2)
#   ./BUILD.sh --platform linux/arm64   -> for the board, from another machine (buildx)
#   ./BUILD.sh -t my-tag           -> custom tag
#   ./BUILD.sh --no-cache          -> rebuild everything
# Models, data and context are not in the image: RUN.sh mounts them.
set -euo pipefail
cd "$(dirname "$0")"
. scripts/lib.sh
load_env

DOCKERFILE=docker/Dockerfile
PLATFORM="${PLATFORM:-}"
EXTRA=()

while [ $# -gt 0 ]; do
  case "$1" in
    --mini) VARIANT=canuseeme_mini ;;
    --variant) VARIANT="$2"; shift ;;
    --ros) DOCKERFILE=docker/Dockerfile.ros2 ;;
    --platform) PLATFORM="$2"; shift ;;
    -t|--tag) IMAGE_TAG="$2"; shift ;;
    --no-cache) EXTRA+=(--no-cache) ;;
    -h|--help) sed -n '2,9p' "$0"; exit 0 ;;
    *) die "unknown option: $1 (see ./BUILD.sh --help)" ;;
  esac
  shift
done

variant_defaults
[ "$DOCKERFILE" = docker/Dockerfile ] && EXTRA+=(--build-arg PYTHON_VERSION="${PYTHON_VERSION:-3.11}")
command -v docker >/dev/null 2>&1 || die "docker is not installed"

BUILD=(docker build)
if [ -n "$PLATFORM" ]; then
  BUILD=(docker buildx build --load --platform "$PLATFORM")
fi

info "Building $IMAGE_NAME:$IMAGE_TAG (variant=$VARIANT, $DOCKERFILE${PLATFORM:+, platform=$PLATFORM})"
"${BUILD[@]}" \
  -f "$DOCKERFILE" \
  --build-arg VARIANT="$VARIANT" \
  "${EXTRA[@]+"${EXTRA[@]}"}" \
  -t "$IMAGE_NAME:$IMAGE_TAG" \
  .
info "Ready: $IMAGE_NAME:$IMAGE_TAG  (start it with ./RUN.sh$([ "$VARIANT" = canuseeme_mini ] && echo ' --mini'))"

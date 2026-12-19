#!/usr/bin/env bash
# Export the image (build it first with ./BUILD.sh).
#   ./EXPORT.sh hub user/canuseeme[:tag]   -> push to Docker Hub (run docker login first)
#   ./EXPORT.sh tar [file.tar.gz]          -> save to build/<image>_<tag>.tar.gz
#   ./EXPORT.sh --mini tar                 -> the canuseeme_mini image
# On the board: gunzip -c file.tar.gz | docker load   (then ./RUN.sh)
set -euo pipefail
cd "$(dirname "$0")"
. scripts/lib.sh
load_env

case "${1:-}" in
  --mini) VARIANT=canuseeme_mini; shift ;;
esac
variant_defaults
IMAGE="$IMAGE_NAME:$IMAGE_TAG"
command -v docker >/dev/null 2>&1 || die "docker is not installed"
docker image inspect "$IMAGE" >/dev/null 2>&1 || die "image $IMAGE does not exist. Run ./BUILD.sh first."

case "${1:-}" in
  hub)
    REMOTE="${2:-${DOCKERHUB_REPO:-}}"
    [ -n "$REMOTE" ] || die "usage: $0 hub user/repository[:tag] (or set DOCKERHUB_REPO)"
    [[ "$REMOTE" == *:* ]] || REMOTE="$REMOTE:$IMAGE_TAG"
    docker tag "$IMAGE" "$REMOTE"
    docker push "$REMOTE"
    info "Pushed: $REMOTE"
    ;;
  tar)
    OUT="${2:-build/$(echo "$IMAGE" | tr '/:' '__').tar.gz}"
    mkdir -p "$(dirname "$OUT")"
    info "Saving $IMAGE to $OUT ..."
    docker save "$IMAGE" | gzip >"$OUT"
    info "Ready: $OUT ($(du -h "$OUT" | cut -f1))"
    ;;
  *)
    sed -n '2,6p' "$0"; exit 1 ;;
esac

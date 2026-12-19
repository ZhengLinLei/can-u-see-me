#!/usr/bin/env bash
# Clean the project.
#   ./CLEAN.sh              -> caches and build leftovers (__pycache__, .pytest_cache, *.egg-info,
#                              build/, half-downloaded *.part files, .DS_Store)
#   ./CLEAN.sh --venv       -> also the virtual environment (VENV_DIR, default .venv)
#   ./CLEAN.sh --docker     -> also the container and image of VARIANT (CONTAINER_NAME, IMAGE_NAME:IMAGE_TAG)
#   ./CLEAN.sh --all        -> caches + venv + docker
#   ./CLEAN.sh --data       -> also the robot's memory (data/memory.db: people, faces, facts). Asks first.
#   ./CLEAN.sh --models     -> also the downloaded models in models/ (GBs to download again). Asks first.
#   ./CLEAN.sh -n           -> only show what would be removed
#   ./CLEAN.sh -y           -> don't ask
set -euo pipefail
cd "$(dirname "$0")"
. scripts/lib.sh
load_env

VENV_DIR="${VENV_DIR:-.venv}"
DRY_RUN=false
ASSUME_YES=false
CLEAN_VENV=false
CLEAN_DOCKER=false
CLEAN_DATA=false
CLEAN_MODELS=false

while [ $# -gt 0 ]; do
  case "$1" in
    --venv) CLEAN_VENV=true ;;
    --docker) CLEAN_DOCKER=true ;;
    --all) CLEAN_VENV=true; CLEAN_DOCKER=true ;;
    --data) CLEAN_DATA=true ;;
    --models) CLEAN_MODELS=true ;;
    -n|--dry-run) DRY_RUN=true ;;
    -y|--yes) ASSUME_YES=true ;;
    -h|--help) sed -n '2,13p' "$0"; exit 0 ;;
    *) die "unknown option: $1 (see ./CLEAN.sh --help)" ;;
  esac
  shift
done

removed=0
remove() {
  local path
  for path in "$@"; do
    [ -e "$path" ] || [ -L "$path" ] || continue
    removed=$((removed + 1))
    if $DRY_RUN; then
      printf 'would remove %s\n' "$path"
    else
      rm -rf -- "$path"
      printf 'removed %s\n' "$path"
    fi
  done
}

# find_paths <find args...>: matches outside the venv and .git, one per line.
find_paths() {
  find . \( -path "./$VENV_DIR" -o -path ./.git \) -prune -o "$@" -print
}

info "Caches and build leftovers"
while IFS= read -r path; do remove "$path"; done < <(
  find_paths \( -type d \( -name __pycache__ -o -name .pytest_cache -o -name '*.egg-info' \) -prune \)
  find_paths -type f \( -name '*.py[co]' -o -name .DS_Store -o -name '*.part' \)
)
remove build dist

if $CLEAN_VENV; then
  info "Virtual environment"
  remove "$VENV_DIR"
fi

if $CLEAN_DOCKER; then
  info "Docker"
  if ! command -v docker >/dev/null 2>&1; then
    warn "docker is not installed, skipping"
  else
    variant_defaults
    if docker container inspect "$CONTAINER_NAME" >/dev/null 2>&1; then
      if $DRY_RUN; then echo "would remove container $CONTAINER_NAME"; else docker rm -f "$CONTAINER_NAME" >/dev/null && echo "removed container $CONTAINER_NAME"; fi
    fi
    if docker image inspect "$IMAGE_NAME:$IMAGE_TAG" >/dev/null 2>&1; then
      if $DRY_RUN; then echo "would remove image $IMAGE_NAME:$IMAGE_TAG"; else docker rmi "$IMAGE_NAME:$IMAGE_TAG" >/dev/null && echo "removed image $IMAGE_NAME:$IMAGE_TAG"; fi
    fi
  fi
fi

if $CLEAN_DATA; then
  info "Robot memory (data/)"
  data_files=()
  while IFS= read -r path; do data_files+=("$path"); done < <(find data -mindepth 1 ! -name .gitkeep -print 2>/dev/null)
  if [ ${#data_files[@]} -eq 0 ]; then
    echo "nothing in data/"
  elif $DRY_RUN || confirm "Delete ${#data_files[@]} file(s) in data/? The robot forgets every person, face and fact."; then
    remove "${data_files[@]}"
  else
    echo "kept data/"
  fi
fi

if $CLEAN_MODELS; then
  info "Downloaded models (models/)"
  model_files=()
  while IFS= read -r path; do model_files+=("$path"); done < <(find models -mindepth 2 -maxdepth 2 ! -name .gitkeep -print 2>/dev/null)
  if [ ${#model_files[@]} -eq 0 ]; then
    echo "nothing in models/"
  elif $DRY_RUN || confirm "Delete ${#model_files[@]} model file(s) ($(du -sh models | cut -f1))? ./scripts/download_models.sh gets them back."; then
    remove "${model_files[@]}"
  else
    echo "kept models/"
  fi
fi

if $DRY_RUN; then
  info "Dry run: $removed path(s) would be removed"
else
  info "Done: $removed path(s) removed"
fi

# Helpers shared by the scripts in the repo root. Source it, don't run it.

info() { printf '>> %s\n' "$*"; }
warn() { printf 'warning: %s\n' "$*" >&2; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

# confirm "question" -> 0 if yes. ASSUME_YES=true answers yes; no terminal answers no.
confirm() {
  ${ASSUME_YES:-false} && return 0
  [ -t 0 ] || return 1
  local answer
  read -r -p ">> $1 [y/N] " answer
  [[ "$answer" =~ ^[Yy] ]]
}

# load_env [file]: exports KEY=value lines of .env without running them as shell code,
# so values like [duck, pato] or {a: 1} need no shell quoting. Same rules as the Python
# loader (src/canuseeme_core/env.py): variables already set win, quotes are removed,
# " # text" after an unquoted value is a comment.
load_env() {
  local file="${1:-${CANUSEEME_ENV_FILE:-.env}}" line key value
  [ -f "$file" ] || return 0
  while IFS= read -r line || [ -n "$line" ]; do
    line="${line#"${line%%[![:space:]]*}"}"
    [[ -z "$line" || "$line" == \#* || "$line" != *=* ]] && continue
    line="${line#export }"
    key="${line%%=*}"
    key="${key%"${key##*[![:space:]]}"}"
    [[ "$key" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]] || { warn "$file: ignored line: $line"; continue; }
    value="${line#*=}"
    value="${value#"${value%%[![:space:]]*}"}"
    if [[ "$value" == \"*\"* ]]; then
      value="${value:1}"; value="${value%%\"*}"
    elif [[ "$value" == \'*\'* ]]; then
      value="${value:1}"; value="${value%%\'*}"
    else
      value="${value%% \#*}"
      value="${value%"${value##*[![:space:]]}"}"
    fi
    [ -z "${!key+x}" ] && export "$key=$value"
  done <"$file"
}

# Names of the CANUSEEME* variables to hand to a container (host-only ones left out).
canuseeme_env_names() {
  compgen -e | grep -E '^CANUSEEME(_CONFIG|_LOG_LEVEL|__.+)$' || true
}

# variant_defaults: VARIANT, IMAGE_NAME and CONTAINER_NAME with their defaults.
variant_defaults() {
  VARIANT="${VARIANT:-canuseeme}"
  case "$VARIANT" in
    canuseeme|canuseeme_mini) ;;
    *) die "VARIANT must be canuseeme or canuseeme_mini (got '$VARIANT')" ;;
  esac
  IMAGE_NAME="${IMAGE_NAME:-${VARIANT//_/-}}"
  IMAGE_TAG="${IMAGE_TAG:-latest}"
  CONTAINER_NAME="${CONTAINER_NAME:-${VARIANT//_/-}}"
}

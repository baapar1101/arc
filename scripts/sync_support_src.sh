#!/usr/bin/env bash
# Keep a read-only checkout of the deployed Hesabix commit for ticket-reply
# Grok Build. Separate from the live app tree so deploys and local dirty files
# never mix with the agent workspace.
#
# Called from update.sh, deploy.sh, hesabix-api-prestart.sh, and
# `hesabix -sync-support-src`. Idempotent. Safe to re-run.
set -euo pipefail

APP_ROOT="${APP_ROOT:-/opt/hesabix}"
APP_GIT="${APP_ROOT}/app"
SUPPORT_SRC="${HESABIX_SUPPORT_SRC_DIR:-${APP_ROOT}/support-src}"
SUPPORT_SRC="${SUPPORT_SRC%/}"

log() { echo "sync-support-src: $*"; }
err() { echo "sync-support-src: ERROR: $*" >&2; }

if [[ ! -d "${APP_GIT}/.git" ]]; then
  err "Hesabix app git is missing at ${APP_GIT}. Run deploy.sh first."
  exit 1
fi

if ! command -v git >/dev/null 2>&1; then
  err "git is not installed."
  exit 1
fi

SHA="$(git -C "${APP_GIT}" rev-parse HEAD)"
if [[ -z "${SHA}" ]]; then
  err "Could not read HEAD of ${APP_GIT}."
  exit 1
fi

unlock_tree() {
  if [[ -e "${SUPPORT_SRC}" ]]; then
    chmod -R u+rwX "${SUPPORT_SRC}" 2>/dev/null || true
  fi
}

lock_tree() {
  if [[ ! -d "${SUPPORT_SRC}" ]]; then
    return 0
  fi
  if id -u www-data >/dev/null 2>&1; then
    chown -R root:www-data "${SUPPORT_SRC}" 2>/dev/null || true
    chmod -R u+rwX,g+rX,o+rX,go-w "${SUPPORT_SRC}" 2>/dev/null || true
  else
    chmod -R a+rX,go-w "${SUPPORT_SRC}" 2>/dev/null || true
  fi
}

looks_like_source() {
  local root="$1"
  [[ -d "${root}/hesabixUI" ]] || [[ -d "${root}/hesabixAPI" ]] || [[ -d "${root}/docs/help-content" ]]
}

current_head() {
  git -C "${SUPPORT_SRC}" rev-parse HEAD 2>/dev/null || true
}

is_registered_worktree() {
  git -C "${APP_GIT}" worktree list --porcelain 2>/dev/null | awk -v p="${SUPPORT_SRC}" '
    $1 == "worktree" {
      if ($2 == p) found = 1
    }
    END { exit found ? 0 : 1 }
  '
}

checkout_sha() {
  git -C "${SUPPORT_SRC}" checkout --detach --force "${SHA}" >/dev/null 2>&1
}

remove_existing() {
  unlock_tree
  if is_registered_worktree; then
    git -C "${APP_GIT}" worktree remove --force "${SUPPORT_SRC}" >/dev/null 2>&1 || true
  fi
  git -C "${APP_GIT}" worktree prune >/dev/null 2>&1 || true
  rm -rf "${SUPPORT_SRC}"
}

create_worktree() {
  mkdir -p "$(dirname "${SUPPORT_SRC}")"
  git -C "${APP_GIT}" worktree add --detach "${SUPPORT_SRC}" "${SHA}" >/dev/null
}

create_local_clone() {
  mkdir -p "$(dirname "${SUPPORT_SRC}")"
  git clone --local --no-hardlinks "${APP_GIT}" "${SUPPORT_SRC}" >/dev/null
  git -C "${SUPPORT_SRC}" checkout --detach --force "${SHA}" >/dev/null
}

update_local_clone() {
  git -C "${SUPPORT_SRC}" fetch --force "${APP_GIT}" "${SHA}" >/dev/null 2>&1 \
    || git -C "${SUPPORT_SRC}" fetch --force "${APP_GIT}" >/dev/null
  git -C "${SUPPORT_SRC}" checkout --detach --force "${SHA}" >/dev/null
}

if [[ -e "${SUPPORT_SRC}" ]] && [[ "$(current_head)" == "${SHA}" ]] && looks_like_source "${SUPPORT_SRC}"; then
  lock_tree
  log "already at ${SHA} (${SUPPORT_SRC})"
  exit 0
fi

if [[ -e "${SUPPORT_SRC}" ]] && { [[ -d "${SUPPORT_SRC}/.git" ]] || [[ -f "${SUPPORT_SRC}/.git" ]]; }; then
  unlock_tree
  if checkout_sha && looks_like_source "${SUPPORT_SRC}"; then
    lock_tree
    log "updated ${SUPPORT_SRC} to ${SHA}"
    exit 0
  fi
  if ! is_registered_worktree; then
    if update_local_clone && looks_like_source "${SUPPORT_SRC}"; then
      lock_tree
      log "fetched ${SUPPORT_SRC} to ${SHA}"
      exit 0
    fi
  fi
  log "existing checkout could not move to ${SHA}; recreating."
  remove_existing
elif [[ -e "${SUPPORT_SRC}" ]]; then
  log "replacing unexpected path ${SUPPORT_SRC}"
  remove_existing
fi

if create_worktree && looks_like_source "${SUPPORT_SRC}"; then
  lock_tree
  log "worktree ${SUPPORT_SRC} at ${SHA}"
  exit 0
fi

log "worktree failed; cloning from local app repo."
remove_existing
if create_local_clone && looks_like_source "${SUPPORT_SRC}"; then
  lock_tree
  log "clone ${SUPPORT_SRC} at ${SHA}"
  exit 0
fi

err "failed to create ${SUPPORT_SRC} at ${SHA}"
exit 1

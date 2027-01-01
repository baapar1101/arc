#!/usr/bin/env bash
# Ensure the pinned Flutter SDK, Dart SDK, and web engine artifacts before web build.
# hesabix -update pulls this script first, then runs it, so existing servers upgrade
# Flutter without a manual SDK install.
# - Default: install the repo pin when the current SDK version differs
# - Set HESABIX_UPDATE_FLUTTER_SDK=0 to keep the installed SDK (fails if it is not the pin)
# - Resolve FLUTTER_STORAGE_BASE_URL to a mirror that has engine artifacts (sky_engine.zip)
# - Download Dart SDK / precache web with storage mirror fallbacks
set -euo pipefail

APP_ROOT="${APP_ROOT:-/opt/hesabix}"
FLUTTER_ROOT="${FLUTTER_ROOT:-/opt/flutter}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# shellcheck source=scripts/mirror_config.sh
if [[ -r "${SCRIPT_DIR}/mirror_config.sh" ]]; then
  # shellcheck disable=SC1091
  source "${SCRIPT_DIR}/mirror_config.sh"
fi
# shellcheck source=scripts/flutter_sdk_pin.sh
if [[ -r "${SCRIPT_DIR}/flutter_sdk_pin.sh" ]]; then
  # shellcheck disable=SC1091
  source "${SCRIPT_DIR}/flutter_sdk_pin.sh"
fi

: "${HESABIX_FLUTTER_VERSION:=3.50.4}"
: "${HESABIX_FLUTTER_REVISION:=fd84ba6db81a704a5cc59ea539c3ecc244c930b3}"
: "${HESABIX_FLUTTER_SDK_TARBALL_URL:=https://shell.hesabix.ir/flutter_linux_${HESABIX_FLUTTER_VERSION}-stable.tar.xz}"

log() { echo "ensure_flutter_sdk: $*" >&2; }

_dart_sdk_ready() {
  local dart_bin="${FLUTTER_ROOT}/bin/cache/dart-sdk/bin/dart"
  [[ -x "$dart_bin" ]] && "$dart_bin" --version >/dev/null 2>&1
}

_ensure_dart_sdk_with_mirror() {
  local base update_script
  update_script="${FLUTTER_ROOT}/bin/internal/update_dart_sdk.sh"
  [[ -f "$update_script" ]] || {
    log "missing ${update_script}"
    return 1
  }
  while IFS= read -r base; do
    [[ -n "$base" ]] || continue
    log "Ensuring Dart SDK via FLUTTER_STORAGE_BASE_URL=${base}"
    if env FLUTTER_STORAGE_BASE_URL="$base" bash "$update_script" >/dev/null 2>&1; then
      if _dart_sdk_ready; then
        log "Dart SDK ready (${base})"
        return 0
      fi
    fi
    rm -f "${FLUTTER_ROOT}/bin/cache/dart-sdk-linux-x64.zip" 2>/dev/null || true
    rm -f "${FLUTTER_ROOT}/bin/cache/dart-sdk-linux-arm64.zip" 2>/dev/null || true
  done < <(hesabix_flutter_storage_fallback_bases)
  return 1
}

_restore_dart_sdk_backup() {
  local dart_sdk="${FLUTTER_ROOT}/bin/cache/dart-sdk"
  local dart_old="${FLUTTER_ROOT}/bin/cache/dart-sdk.old"
  if [[ -d "${dart_old}/bin" ]]; then
    log "Restoring Dart SDK from dart-sdk.old"
    rm -rf "$dart_sdk"
    mv "$dart_old" "$dart_sdk"
    _dart_sdk_ready
    return $?
  fi
  return 1
}

_installed_flutter_version() {
  local json="${FLUTTER_ROOT}/bin/cache/flutter.version.json"
  local ver=""
  if [[ -f "$json" ]] && command -v python3 >/dev/null 2>&1; then
    ver="$(python3 - "$json" <<'PY'
import json, sys
try:
    print(json.load(open(sys.argv[1], encoding="utf-8")).get("frameworkVersion") or "")
except Exception:
    print("")
PY
)"
  fi
  if [[ -z "$ver" && -f "${FLUTTER_ROOT}/version" ]]; then
    ver="$(tr -d '[:space:]' < "${FLUTTER_ROOT}/version")"
  fi
  printf '%s' "$ver"
}

_installed_flutter_revision() {
  local json="${FLUTTER_ROOT}/bin/cache/flutter.version.json"
  local rev=""
  if [[ -f "$json" ]] && command -v python3 >/dev/null 2>&1; then
    rev="$(python3 - "$json" <<'PY'
import json, sys
try:
    data = json.load(open(sys.argv[1], encoding="utf-8"))
    print(data.get("frameworkRevision") or "")
except Exception:
    print("")
PY
)"
  fi
  if [[ -z "$rev" && -d "${FLUTTER_ROOT}/.git" ]]; then
    rev="$(git -C "$FLUTTER_ROOT" rev-parse HEAD 2>/dev/null || true)"
  fi
  printf '%s' "$rev"
}

_flutter_pin_matches() {
  local ver rev
  ver="$(_installed_flutter_version)"
  rev="$(_installed_flutter_revision)"
  [[ -n "$ver" && "$ver" == "$HESABIX_FLUTTER_VERSION" ]] && return 0
  [[ -n "$rev" && "$rev" == "$HESABIX_FLUTTER_REVISION" ]] && return 0
  return 1
}

_sdk_upgrade_enabled() {
  local flag="${HESABIX_UPDATE_FLUTTER_SDK:-1}"
  [[ "$flag" =~ ^(1|[Yy]|[Yy][Ee][Ss]|true)$ ]]
}

_avail_kb() {
  local path="$1"
  df -Pk "$path" 2>/dev/null | awk 'NR==2 {print $4}'
}

_require_free_space() {
  local path="$1"
  local need_kb="$2"
  local avail
  mkdir -p "$path" 2>/dev/null || true
  avail="$(_avail_kb "$path")"
  [[ -n "$avail" ]] || return 0
  if [[ "$avail" -lt "$need_kb" ]]; then
    log "Not enough free space on ${path}: ${avail} KiB available, need about ${need_kb} KiB"
    return 1
  fi
}

_work_tmpdir() {
  local candidate avail
  for candidate in /tmp "$(dirname "$FLUTTER_ROOT")" "${APP_ROOT}"; do
    [[ -n "$candidate" ]] || continue
    mkdir -p "$candidate" 2>/dev/null || true
    avail="$(_avail_kb "$candidate")"
    if [[ -z "$avail" || "$avail" -ge 2000000 ]]; then
      printf '%s' "$candidate"
      return 0
    fi
  done
  printf '%s' "$(dirname "$FLUTTER_ROOT")"
}

_verify_tarball() {
  local f="$1"
  [[ -f "$f" ]] || return 1
  tar -tJf "$f" >/dev/null 2>&1
}

_download_tarball() {
  local url="$1"
  local dest="$2"
  local curl_http=()
  [[ "${FLUTTER_SDK_CURL_HTTP11:-1}" != "0" ]] && curl_http=(--http1.1)
  if [[ "$url" == file://* ]]; then
    cp -f "${url#file://}" "$dest"
    return $?
  fi
  if [[ "$url" == /* && -f "$url" ]]; then
    cp -f "$url" "$dest"
    return $?
  fi
  command -v curl >/dev/null 2>&1 || {
    log "curl is required to download the Flutter SDK"
    return 1
  }
  curl -fL "${curl_http[@]}" --connect-timeout "${FLUTTER_SDK_CONNECT_TIMEOUT:-120}" \
    --retry 5 --retry-delay 8 --retry-connrefused \
    -C - -o "$dest" "$url"
}

_tarball_urls() {
  local arch url
  arch="$(uname -m)"
  if [[ -n "${FLUTTER_SDK_TARBALL_URL:-}" ]]; then
    printf '%s\n' "${FLUTTER_SDK_TARBALL_URL}"
  fi
  printf '%s\n' "${HESABIX_FLUTTER_SDK_TARBALL_URL}"
  if [[ "$arch" == "x86_64" || "$arch" == "amd64" ]]; then
    printf '%s\n' "https://storage.flutter-io.cn/flutter_infra_release/releases/stable/linux/flutter_linux_${HESABIX_FLUTTER_VERSION}-stable.tar.xz"
    printf '%s\n' "https://storage.googleapis.com/flutter_infra_release/releases/stable/linux/flutter_linux_${HESABIX_FLUTTER_VERSION}-stable.tar.xz"
  elif [[ "$arch" == "aarch64" || "$arch" == "arm64" ]]; then
    printf '%s\n' "https://storage.flutter-io.cn/flutter_infra_release/releases/stable/linux/flutter_linux_arm64_${HESABIX_FLUTTER_VERSION}-stable.tar.xz"
    printf '%s\n' "https://storage.googleapis.com/flutter_infra_release/releases/stable/linux/flutter_linux_arm64_${HESABIX_FLUTTER_VERSION}-stable.tar.xz"
  fi
}

_replace_flutter_root_from_dir() {
  local src="$1"
  local parent backup
  parent="$(dirname "$FLUTTER_ROOT")"
  backup="${FLUTTER_ROOT}.hesabix-prev"
  [[ -x "${src}/bin/flutter" ]] || {
    log "Extracted Flutter SDK is missing ${src}/bin/flutter"
    return 1
  }
  rm -rf "$backup"
  if [[ -d "$FLUTTER_ROOT" ]]; then
    mv "$FLUTTER_ROOT" "$backup"
  fi
  if ! mv "$src" "$FLUTTER_ROOT"; then
    log "Failed to install Flutter SDK into ${FLUTTER_ROOT}"
    rm -rf "$FLUTTER_ROOT"
    if [[ -d "$backup" ]]; then
      mv "$backup" "$FLUTTER_ROOT"
    fi
    return 1
  fi
  if [[ -d "$backup" ]]; then
    chown -R --reference="$backup" "$FLUTTER_ROOT" 2>/dev/null || true
  fi
  if ! _probe_flutter_pin_after_install; then
    log "Installed Flutter is $(_installed_flutter_version) after replace; expected ${HESABIX_FLUTTER_VERSION}"
    rm -rf "$FLUTTER_ROOT"
    if [[ -d "$backup" ]]; then
      mv "$backup" "$FLUTTER_ROOT"
    fi
    return 1
  fi
  rm -rf "$backup"
  git config --global --add safe.directory "$FLUTTER_ROOT" 2>/dev/null || true
  log "Flutter SDK ${HESABIX_FLUTTER_VERSION} installed at ${FLUTTER_ROOT}"
  return 0
}

_probe_flutter_pin_after_install() {
  if _flutter_pin_matches; then
    return 0
  fi
  if [[ -x "${FLUTTER_ROOT}/bin/flutter" ]]; then
    "${FLUTTER_ROOT}/bin/flutter" --version --suppress-analytics >/dev/null 2>&1 || true
  fi
  _flutter_pin_matches
}

_install_flutter_from_tarball() {
  local url tb extract_dir extracted parent work
  parent="$(dirname "$FLUTTER_ROOT")"
  mkdir -p "$parent"
  _require_free_space "$parent" 4500000 || return 1
  work="$(_work_tmpdir)"
  _require_free_space "$work" 2000000 || return 1
  tb="$(mktemp "${work}/flutter_sdk.XXXXXX.tar.xz")"
  extract_dir="$(mktemp -d "${work}/flutter_sdk_extract.XXXXXX")"

  while IFS= read -r url; do
    [[ -n "$url" ]] || continue
    log "Downloading Flutter ${HESABIX_FLUTTER_VERSION} from ${url}"
    rm -f "$tb"
    if ! _download_tarball "$url" "$tb"; then
      log "Download failed: ${url}"
      continue
    fi
    if ! _verify_tarball "$tb"; then
      log "Tarball integrity check failed: ${url}"
      continue
    fi
    rm -rf "$extract_dir"
    extract_dir="$(mktemp -d "${work}/flutter_sdk_extract.XXXXXX")"
    if ! tar -xJf "$tb" -C "$extract_dir"; then
      log "Failed to extract ${url}"
      continue
    fi
    extracted=""
    if [[ -x "${extract_dir}/flutter/bin/flutter" ]]; then
      extracted="${extract_dir}/flutter"
    else
      extracted="$(find "$extract_dir" -maxdepth 2 -type f -path '*/bin/flutter' | head -1 | xargs -r dirname | xargs -r dirname)"
    fi
    if [[ -n "$extracted" ]] && _replace_flutter_root_from_dir "$extracted"; then
      rm -f "$tb"
      rm -rf "$extract_dir"
      return 0
    fi
  done < <(_tarball_urls | awk 'NF && !seen[$0]++')

  rm -f "$tb"
  rm -rf "$extract_dir"
  return 1
}

_git_flutter_urls() {
  local current=""
  if [[ -d "${FLUTTER_ROOT}/.git" ]]; then
    current="$(git -C "$FLUTTER_ROOT" remote get-url origin 2>/dev/null || true)"
    [[ -n "$current" ]] && printf '%s\n' "$current"
  fi
  [[ -n "${FLUTTER_SDK_GIT_URL:-}" ]] && printf '%s\n' "${FLUTTER_SDK_GIT_URL}"
  printf '%s\n' \
    "https://github.com/flutter/flutter.git" \
    "https://mirrors.tuna.tsinghua.edu.cn/git/flutter-sdk.git" \
    "https://gitee.com/mirrors/Flutter.git"
}

_install_flutter_from_git_tag() {
  local url tmp parent
  parent="$(dirname "$FLUTTER_ROOT")"
  _require_free_space "$parent" 4000000 || return 1
  tmp="$(mktemp -d "$(_work_tmpdir)/flutter_sdk_git.XXXXXX")"
  while IFS= read -r url; do
    [[ -n "$url" ]] || continue
    log "Cloning Flutter ${HESABIX_FLUTTER_VERSION} from ${url}"
    rm -rf "${tmp:?}/flutter"
    if git clone --depth 1 --branch "${HESABIX_FLUTTER_VERSION}" "$url" "${tmp}/flutter"; then
      if _replace_flutter_root_from_dir "${tmp}/flutter"; then
        rm -rf "$tmp"
        return 0
      fi
    fi
  done < <(_git_flutter_urls | awk 'NF && !seen[$0]++')
  rm -rf "$tmp"
  return 1
}

ensure_pinned_flutter_sdk() {
  local current
  git config --global --add safe.directory "$FLUTTER_ROOT" 2>/dev/null || true
  current="$(_installed_flutter_version)"
  if _flutter_pin_matches; then
    log "Flutter SDK already ${HESABIX_FLUTTER_VERSION}"
    return 0
  fi

  if ! _sdk_upgrade_enabled; then
    log "Flutter SDK is ${current:-unknown}; this release needs ${HESABIX_FLUTTER_VERSION}. Unset HESABIX_UPDATE_FLUTTER_SDK=0 so hesabix -update can upgrade it."
    return 1
  fi

  log "Flutter SDK is ${current:-missing}; upgrading to ${HESABIX_FLUTTER_VERSION}"
  if _install_flutter_from_tarball; then
    return 0
  fi
  log "Tarball install failed; trying git tag ${HESABIX_FLUTTER_VERSION}"
  if _install_flutter_from_git_tag; then
    return 0
  fi
  log "Could not install Flutter ${HESABIX_FLUTTER_VERSION}"
  return 1
}

ensure_flutter_dart_sdk() {
  [[ -d "$FLUTTER_ROOT" ]] || {
    log "Flutter not found at ${FLUTTER_ROOT}"
    return 1
  }
  git config --global --add safe.directory "$FLUTTER_ROOT" 2>/dev/null || true

  if _dart_sdk_ready; then
    log "Dart SDK already OK"
    return 0
  fi

  if declare -F hesabix_flutter_storage_fallback_bases >/dev/null 2>&1 && _ensure_dart_sdk_with_mirror; then
    return 0
  fi

  if _restore_dart_sdk_backup; then
    log "Using backed-up Dart SDK"
    return 0
  fi

  log "Could not provision Dart SDK from any mirror"
  return 1
}

_web_artifacts_ready() {
  [[ -d "${FLUTTER_ROOT}/bin/cache/flutter_web_sdk/lib" ]] \
    && [[ -d "${FLUTTER_ROOT}/bin/cache/pkg/sky_engine/lib" ]]
}

ensure_flutter_web_artifacts() {
  local flutter_bin="${FLUTTER_ROOT}/bin/flutter"
  [[ -x "$flutter_bin" ]] || flutter_bin="$(command -v flutter 2>/dev/null || true)"
  [[ -n "$flutter_bin" ]] || {
    log "flutter binary not found"
    return 1
  }

  if _web_artifacts_ready; then
    log "Flutter web artifacts already cached; skipping precache"
    return 0
  fi

  local storage_resolved=0
  if declare -F hesabix_resolve_flutter_storage_base_url >/dev/null 2>&1; then
    if hesabix_resolve_flutter_storage_base_url; then
      storage_resolved=1
    fi
  fi
  if [[ "$storage_resolved" -eq 0 ]]; then
    export FLUTTER_STORAGE_BASE_URL="${FLUTTER_STORAGE_BASE_URL:-https://storage.flutter-io.cn}"
    log "Storage mirror probe failed; using fallback FLUTTER_STORAGE_BASE_URL=${FLUTTER_STORAGE_BASE_URL}"
  fi

  export PUB_HOSTED_URL="${PUB_HOSTED_URL:-https://f.mirror.hesabix.ir/pub}"
  export PATH="${FLUTTER_ROOT}/bin:/snap/bin:${PATH:-}"
  log "Precaching Flutter web artifacts (FLUTTER_STORAGE_BASE_URL=${FLUTTER_STORAGE_BASE_URL})"
  if env PUB_HOSTED_URL="${PUB_HOSTED_URL}" FLUTTER_STORAGE_BASE_URL="${FLUTTER_STORAGE_BASE_URL}" \
    "$flutter_bin" precache --web --no-android --no-ios --no-linux --no-macos --no-windows --no-fuchsia; then
    log "Flutter web artifacts precached"
    return 0
  fi

  if _web_artifacts_ready; then
    log "precache reported failure but web artifacts are present; continuing"
    return 0
  fi

  log "flutter precache --web failed"
  return 1
}

main() {
  if declare -F hesabix_apply_flutter_mirror_env >/dev/null 2>&1; then
    hesabix_apply_flutter_mirror_env
  else
    export PUB_HOSTED_URL="${PUB_HOSTED_URL:-https://f.mirror.hesabix.ir/pub}"
    export FLUTTER_STORAGE_BASE_URL="${FLUTTER_STORAGE_BASE_URL:-https://f.mirror.hesabix.ir/gcs}"
  fi

  ensure_pinned_flutter_sdk
  ensure_flutter_dart_sdk
  ensure_flutter_web_artifacts
}

if [[ "${HESABIX_FLUTTER_ENSURE_LIB:-0}" != "1" ]]; then
  main "$@"
fi

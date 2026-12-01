#!/usr/bin/env bash
# ARC operator evidence collector; no deployment, database writes or service changes.
set -euo pipefail
root=/opt/hesabix-backend
backup=
while (($#)); do
  case "$1" in
    --root) [[ $# -ge 2 ]] || exit 2; root=$2; shift 2;;
    --backup) [[ $# -ge 2 ]] || exit 2; backup=$2; shift 2;;
    --help|-h) echo 'Usage: sudo bash arc-production-preflight.sh [--root INSTALL_DIR] [--backup EXISTING_DUMP]'; exit 0;;
    *) echo 'Unknown argument' >&2; exit 2;;
  esac
done
source_dir="$root/source"
failed=0
report() { printf '%s=%s\n' "$1" "$2"; }
unknown() { report "$1" UNKNOWN; failed=1; }
compose() { (cd "$source_dir" && docker compose --project-name hesabix-backend --env-file "$root/.env" -f docker-compose.backend.yml "$@"); }
report candidate_source f8fee54f9696ad1de68e26bb8dc64f94f17a7825
report expected_alembic_revision 20261201_000001_ai_skills_repair
report checked_at "$(date -u +%FT%TZ)"
if [[ ! -d "$source_dir/.git" || ! -f "$root/.env" || ! -f "$source_dir/docker-compose.backend.yml" ]]; then
  report installation UNKNOWN_OR_NONSTANDARD
  exit 1
fi
report installation STANDARD_DOCKER_LAYOUT
if sha=$(git -c safe.directory="$source_dir" -C "$source_dir" rev-parse HEAD 2>/dev/null) && [[ $sha =~ ^[0-9a-f]{40}$ ]]; then
  report checkout_sha "$sha"
else unknown checkout_sha; fi
if changes=$(git -c safe.directory="$source_dir" -C "$source_dir" status --porcelain 2>/dev/null); then
  if [[ -z $changes ]]; then report checkout_dirty no; else report checkout_dirty yes; fi
else unknown checkout_dirty; fi
if ! command -v docker >/dev/null || ! docker compose version >/dev/null 2>&1; then unknown docker_compose; exit 1; fi
for service in api db redis; do
  if id=$(compose ps -q "$service" 2>/dev/null) && [[ $id =~ ^[0-9a-f]{12,64}$ ]]; then
    state=$(docker inspect --format '{{.State.Status}}' "$id" 2>/dev/null || true)
    if [[ $state == running ]]; then report "${service}_state" running; else unknown "${service}_state"; fi
    if [[ $service == api ]]; then
      img=$(docker inspect --format '{{.Image}}' "$id" 2>/dev/null || true)
      if [[ $img =~ ^sha256:[0-9a-f]{64}$ ]]; then report running_api_image_id "$img"; else unknown running_api_image_id; fi
    fi
  else unknown "${service}_state"; fi
done
if revision=$(compose exec -T db sh -c 'export PGOPTIONS="-c default_transaction_read_only=on -c statement_timeout=5000"; psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "SELECT version_num FROM alembic_version ORDER BY version_num"' 2>/dev/null) && [[ -n $revision ]] && ! grep -qEv '^[A-Za-z0-9_]{1,128}$' <<<"$revision"; then
  while IFS= read -r rev; do report database_alembic_revision "$rev"; done <<<"$revision"
else unknown database_alembic_revision; fi
if health=$(compose exec -T api python -c 'import json,re,urllib.request; d=json.load(urllib.request.urlopen("http://127.0.0.1:8000/api/v1/health",timeout=10)); a=d.get("data",{}); s=a.get("services",{}); v=a.get("version"); assert isinstance(v,str) and re.fullmatch(r"[A-Za-z0-9._+-]{1,80}",v); print("backend_reported_version="+v); print("backend_health="+("OK" if d.get("success") is True and a.get("status")=="ok" and s.get("database")=="ok" and s.get("redis") in ("ok","disabled") else "UNHEALTHY"))' 2>/dev/null); then
  if [[ $health =~ ^backend_reported_version=[A-Za-z0-9._+-]+$'\n'backend_health=(OK|UNHEALTHY)$ ]]; then
    printf '%s\n' "$health"
    [[ $health == *backend_health=OK ]] || failed=1
  else unknown backend_health; fi
else unknown backend_health; fi
if [[ -n $backup ]]; then
  # Only an operator-selected existing archive is read; no restore is performed.
  if [[ -f $backup && -s $backup && ! -L $backup ]] && compose exec -T db pg_restore --list < "$backup" >/dev/null 2>&1 && compose exec -T db pg_restore --exit-on-error --file=/dev/null < "$backup" >/dev/null 2>&1; then
    hash=$(sha256sum < "$backup"); report backup_sha256 "${hash%% *}"
    report backup_bytes "$(stat -c %s -- "$backup")"
    report backup_archive_readable YES
  else unknown backup_archive_readable; fi
else report backup_archive_readable NOT_CHECKED; fi
report backup_restore_verified NO_NOT_PERFORMED
report running_source_sha_verified NO_CHECKOUT_AND_IMAGE_RECORDED_ONLY
report production_release_approved NO
if ((failed)); then report evidence_collection INCOMPLETE; exit 1; fi
report evidence_collection COMPLETE_READ_ONLY_CHECKS

#!/usr/bin/env bash
# Run ONLY on a dedicated non-production Docker host, with a trusted local custom-format archive.
set -euo pipefail
umask 077
usage() {
  echo 'Usage: bash arc-restore-rehearsal.sh --backup FILE --sha256 SHA256 --expected-revision REV --non-production-host'
}
fail() { printf 'restore_rehearsal=FAILED (%s)\n' "$1" >&2; exit 1; }
backup= expected_hash= expected_revision= confirmed=no
while (($#)); do
  case "$1" in
    --backup|--sha256|--expected-revision)
      [[ $# -ge 2 ]] || { usage >&2; exit 2; }
      case "$1" in --backup) backup=$2;; --sha256) expected_hash=$2;; --expected-revision) expected_revision=$2;; esac
      shift 2;;
    --non-production-host) confirmed=yes; shift;;
    --help|-h) usage; exit 0;;
    *) usage >&2; exit 2;;
  esac
done
[[ $confirmed == yes ]] || fail 'explicit non-production host confirmation required'
[[ -n $backup && -f $backup && -s $backup && ! -L $backup ]] || fail 'missing, empty or symlink archive'
[[ $expected_hash =~ ^[a-f0-9]{64}$ ]] || fail 'invalid expected SHA-256'
[[ $expected_revision =~ ^[A-Za-z0-9_]{1,128}$ ]] || fail 'invalid expected revision'
command -v docker >/dev/null || fail 'Docker is unavailable'
# Use only a locally installed PostgreSQL 17 image. No automatic pulls or host mounts.
docker image inspect postgres:17 >/dev/null 2>&1 || fail 'prepare trusted postgres:17 image on the isolated host first'
hash=$(sha256sum < "$backup")
[[ ${hash%% *} == "$expected_hash" ]] || fail 'archive checksum mismatch'
# Unique disposable container ID; no published ports, no external network, no bind mounts.
container_id=
cleanup() {
  if [[ $container_id =~ ^[a-f0-9]{64}$ ]]; then
    docker rm -f -v "$container_id" >/dev/null 2>&1 || {
      printf 'cleanup=FAILED; remove isolated container manually: %s\n' "$container_id" >&2
      return 1
    }
  fi
}
trap 'cleanup' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
container_id=$(docker run -d --network none --label arc.restore.rehearsal=true \
  -e POSTGRES_HOST_AUTH_METHOD=trust -e POSTGRES_DB=arc_restore_check \
  postgres:17 2>/dev/null) || fail 'cannot start isolated PostgreSQL'
[[ $container_id =~ ^[a-f0-9]{64}$ ]] || fail 'unexpected container ID'
ready=no
for ((i=0; i<90; i++)); do
  if docker exec "$container_id" pg_isready -h 127.0.0.1 -U postgres -d arc_restore_check >/dev/null 2>&1; then ready=yes; break; fi
  sleep 1
done
[[ $ready == yes ]] || fail 'isolated PostgreSQL did not become ready'
# Do not output archive contents or error messages that could include business data.
docker exec -i "$container_id" pg_restore --list < "$backup" >/dev/null 2>&1 || fail 'archive TOC invalid'
docker exec -i "$container_id" pg_restore --exit-on-error --no-owner --no-privileges \
  -U postgres -d arc_restore_check < "$backup" >/dev/null 2>&1 || fail 'restore failed; inspect privately on isolated host'
revision=$(docker exec "$container_id" psql -X -v ON_ERROR_STOP=1 -U postgres -d arc_restore_check \
  -Atc 'SELECT version_num FROM public.alembic_version ORDER BY version_num' 2>/dev/null) || fail 'restored Alembic revision unavailable'
[[ $revision == "$expected_revision" ]] || fail 'restored Alembic revision mismatch or multiple heads'
tables=$(docker exec "$container_id" psql -X -v ON_ERROR_STOP=1 -U postgres -d arc_restore_check \
  -Atc "SELECT count(*) FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE'" 2>/dev/null) || fail 'cannot inspect restored schema'
[[ $tables =~ ^[1-9][0-9]*$ ]] || fail 'no restored public tables'
hash=$(sha256sum < "$backup")
[[ ${hash%% *} == "$expected_hash" ]] || fail 'archive changed during rehearsal'
cleanup || fail 'cleanup failed'
container_id=
trap - EXIT
printf 'backup_sha256=%s\nrestored_alembic_revision=%s\nrestored_public_tables=%s\n' "$expected_hash" "$revision" "$tables"
printf 'restore_rehearsal=PASS\nproduction_release_approved=NO\n'

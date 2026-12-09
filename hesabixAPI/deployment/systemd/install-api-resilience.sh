#!/usr/bin/env bash
# Bind API to localhost, cap concurrency, kill stuck workers, auto-restart on a full accept queue.
# Usage: sudo bash install-api-resilience.sh [--restart]
set -euo pipefail

RESTART=0
if [[ "${1:-}" == "--restart" ]]; then
  RESTART=1
fi

if [[ "${EUID}" -ne 0 ]]; then
  echo "run as root" >&2
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
API_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
if [[ ! -x "${API_DIR}/.venv/bin/uvicorn" ]]; then
  if [[ -x /opt/hesabix/app/hesabixAPI/.venv/bin/uvicorn ]]; then
    API_DIR=/opt/hesabix/app/hesabixAPI
  elif [[ -x /var/www/arc/hesabixAPI/.venv/bin/uvicorn ]]; then
    API_DIR=/var/www/arc/hesabixAPI
  fi
fi

workers=2
exec_start="$(systemctl show -p ExecStart --value hesabix-api 2>/dev/null || true)"
if [[ "${exec_start}" =~ --workers[[:space:]]+([0-9]+) ]]; then
  workers="${BASH_REMATCH[1]}"
fi
if [[ ! "${workers}" =~ ^[0-9]+$ ]] || [[ "${workers}" -lt 1 ]]; then
  workers=2
fi
if [[ "${workers}" -gt 16 ]]; then
  workers=16
fi

mem_kb="$(awk '/MemTotal:/ {print $2}' /proc/meminfo 2>/dev/null || echo 0)"
memory_max="5G"
memory_high="4G"
if [[ "${mem_kb}" =~ ^[0-9]+$ ]] && [[ "${mem_kb}" -ge 16777216 ]]; then
  memory_max="10G"
  memory_high="8G"
elif [[ "${mem_kb}" =~ ^[0-9]+$ ]] && [[ "${mem_kb}" -ge 12582912 ]]; then
  memory_max="7G"
  memory_high="5G"
fi

dropin_dir=/etc/systemd/system/hesabix-api.service.d
mkdir -p "${dropin_dir}"
cat > "${dropin_dir}/50-accept-hardening.conf" <<EOF
[Service]
TimeoutStopSec=25
MemoryMax=${memory_max}
MemoryHigh=${memory_high}
LimitNOFILE=65535
ExecStart=
ExecStart=${API_DIR}/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers ${workers} --limit-concurrency 500 --backlog 512 --timeout-graceful-shutdown 15 --log-level error
EOF

install -d -m 0755 /usr/local/lib/hesabix
install -m 0755 "${SCRIPT_DIR}/hesabix-api-healthcheck.sh" /usr/local/lib/hesabix/hesabix-api-healthcheck.sh
install -m 0644 "${SCRIPT_DIR}/hesabix-api-healthcheck.service" /etc/systemd/system/hesabix-api-healthcheck.service
install -m 0644 "${SCRIPT_DIR}/hesabix-api-healthcheck.timer" /etc/systemd/system/hesabix-api-healthcheck.timer

systemctl daemon-reload
systemctl enable --now hesabix-api-healthcheck.timer >/dev/null

if [[ "${RESTART}" -eq 1 ]]; then
  systemctl restart hesabix-api
fi

echo "API resilience installed (workers=${workers} host=127.0.0.1 MemoryMax=${memory_max})."

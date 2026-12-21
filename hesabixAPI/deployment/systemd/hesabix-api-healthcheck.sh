#!/usr/bin/env bash
# Restart hesabix-api when it is running but no longer accepting work.
# Detects a full listen backlog (the Dec 2026 login/captcha outage) and HTTP health failures.
set -u
STATE_DIR="${HESABIX_API_HEALTHCHECK_STATE_DIR:-/run/hesabix-api-healthcheck}"
HEALTH_URL="${HESABIX_API_HEALTH_URL:-http://127.0.0.1:8000/api/v1/health}"
MIN_UPTIME_SEC="${HESABIX_API_HEALTHCHECK_MIN_UPTIME_SEC:-120}"
FAILS_NEEDED="${HESABIX_API_HEALTHCHECK_FAILS:-3}"
COOLDOWN_SEC="${HESABIX_API_HEALTHCHECK_COOLDOWN_SEC:-300}"
RECVQ_LIMIT="${HESABIX_API_HEALTHCHECK_RECVQ_LIMIT:-200}"
CURL_MAX_TIME="${HESABIX_API_HEALTHCHECK_CURL_MAX_TIME:-4}"

mkdir -p "${STATE_DIR}"
fails_file="${STATE_DIR}/fails"
restart_file="${STATE_DIR}/last_restart"

if ! systemctl is-active --quiet hesabix-api; then
  echo 0 > "${fails_file}"
  exit 0
fi

main_pid="$(systemctl show -p MainPID --value hesabix-api 2>/dev/null || echo 0)"
if [[ "${main_pid}" =~ ^[0-9]+$ ]] && [[ "${main_pid}" -gt 1 ]]; then
  uptime_sec="$(ps -o etimes= -p "${main_pid}" 2>/dev/null | tr -d ' ')"
  if [[ "${uptime_sec}" =~ ^[0-9]+$ ]] && [[ "${uptime_sec}" -lt "${MIN_UPTIME_SEC}" ]]; then
    exit 0
  fi
fi

recvq=0
ss_line="$(ss -lntH 'sport = :8000' 2>/dev/null | head -n 1 || true)"
if [[ -n "${ss_line}" ]]; then
  recvq="$(awk '{print $2}' <<<"${ss_line}")"
fi
if [[ ! "${recvq}" =~ ^[0-9]+$ ]]; then
  recvq=0
fi

healthy=0
if [[ "${recvq}" -le "${RECVQ_LIMIT}" ]]; then
  body="$(curl -fsS --max-time "${CURL_MAX_TIME}" "${HEALTH_URL}" 2>/dev/null || true)"
  if [[ "${body}" == *'"status":"ok"'* ]] || [[ "${body}" == *'"status": "ok"'* ]]; then
    healthy=1
  fi
fi

if [[ "${healthy}" -eq 1 ]]; then
  echo 0 > "${fails_file}"
  exit 0
fi

fails=0
if [[ -f "${fails_file}" ]]; then
  fails="$(cat "${fails_file}" 2>/dev/null || echo 0)"
fi
if [[ ! "${fails}" =~ ^[0-9]+$ ]]; then
  fails=0
fi
fails=$((fails + 1))
echo "${fails}" > "${fails_file}"

if [[ "${fails}" -lt "${FAILS_NEEDED}" ]]; then
  logger -t hesabix-api-healthcheck "unhealthy (${fails}/${FAILS_NEEDED}) recvq=${recvq}"
  exit 0
fi

now="$(date +%s)"
if [[ -f "${restart_file}" ]]; then
  last="$(cat "${restart_file}" 2>/dev/null || echo 0)"
  if [[ "${last}" =~ ^[0-9]+$ ]] && [[ $((now - last)) -lt "${COOLDOWN_SEC}" ]]; then
    exit 0
  fi
fi

logger -t hesabix-api-healthcheck "restarting hesabix-api (recvq=${recvq} fails=${fails})"
echo "${now}" > "${restart_file}"
echo 0 > "${fails_file}"
systemctl restart hesabix-api
exit 0

from pathlib import Path


def test_healthcheck_script_detects_backlog_and_cools_down():
	script = Path(__file__).resolve().parents[1] / "deployment" / "systemd" / "hesabix-api-healthcheck.sh"
	text = script.read_text(encoding="utf-8")
	assert "sport = :8000" in text
	assert "systemctl restart hesabix-api" in text
	assert "COOLDOWN_SEC" in text
	assert "MIN_UPTIME_SEC" in text

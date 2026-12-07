"""Dedicated loopback connector rehearsal only. Never start the full API."""
import os
import sys

REQUIRED = {
    "ARC_HYBRID_REHEARSAL": "1",
    "ARC_STAGING_CONNECTOR_READONLY": "1",
    "ARC_STAGING_HTTP_ONLY": "1",
    "ARC_STAGING_API_PREFLIGHT": "1",
    "ARC_STAGING_BLOB_PREFLIGHT": "1",
    "HESABIX_ENV_FILE": "/dev/null",
    "HESABIX_BACKGROUND_JOBS_ENABLED": "false",
    "HESABIX_RUN_NOTIFICATION_MODERATION_IN_API": "false",
    "VERCEL_ENV": "preview",
    "ARC_STAGING_EXPECTED_CACHE_TARGET": "127.0.0.1:16379",
    "ARC_STAGING_EXPECTED_QUEUE_TARGET": "127.0.0.1:16380",
    "ARC_STAGING_EXPECTED_MEDIA_TARGET": "127.0.0.1:16381",
}


def main():
    try:
        if any(os.environ.get(k) != v for k, v in REQUIRED.items()):
            raise ValueError("Explicit isolated rehearsal required")
        if sys.argv[1:] not in ([], ["--check-config"]):
            raise ValueError("Unexpected arguments")
        from arc_staging_connector_readonly import create_app
        app = create_app()
        if sys.argv[1:]:
            print("ARC_HYBRID_CONFIG_VALID (no connections opened)")
            return 0
        import uvicorn
        server = uvicorn.Server(uvicorn.Config(
            app, host="127.0.0.1", port=8000, workers=1,
            access_log=False, proxy_headers=False, log_level="critical"))
        server.run()
        # Lifespan clears app.state.ready on a normal shutdown.
        return 0 if server.started else 1
    except Exception:
        print("ARC_HYBRID_REHEARSAL_REFUSED", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

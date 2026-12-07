"""Generate a loopback-only TLS proxy for the isolated connector rehearsal."""
import argparse
from pathlib import Path
import re

DNS = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+"
DENIED = {"arc-api-black.vercel.app", "arc-api-baapar1101s-projects.vercel.app",
          "arc-crm-baapar1101s-projects.vercel.app"}


def render(hostname, tls_dir, state_dir):
    if (not isinstance(hostname, str) or len(hostname) > 253
            or not re.fullmatch(DNS, hostname) or hostname in DENIED
            or hostname == "tamastore.ir" or hostname.endswith(".tamastore.ir")):
        raise ValueError("Dedicated staging DNS name required")
    for directory in (tls_dir, state_dir):
        if (not re.fullmatch(r"/[a-zA-Z0-9_./-]+", str(directory))
                or ".." in Path(directory).parts):
            raise ValueError("Safe absolute directory required")
    if Path(tls_dir) == Path(state_dir):
        raise ValueError("Separate TLS and state directories required")
    return f"""# Isolated staging process. Never install over the production proxy.
worker_processes 1;
pid {state_dir}/nginx.pid;
error_log /dev/null emerg;
events {{ worker_connections 64; }}
http {{
    access_log off;
    server_tokens off;
    client_body_temp_path {state_dir}/body;
    proxy_temp_path {state_dir}/proxy;
    map "$request_method:$request_uri" $arc_allowed {{
        default 0;
        "~^GET:/api/v1/telephony/connector/preflight\\?nonce=[0-9a-f]{{32}}$" 1;
    }}
    server {{
        listen 127.0.0.1:9444 ssl;
        server_name {hostname};
        ssl_certificate {tls_dir}/public.crt;
        ssl_certificate_key {tls_dir}/public.key;
        ssl_protocols TLSv1.2 TLSv1.3;
        ssl_session_tickets off;
        client_max_body_size 1k;
        client_header_timeout 5s;
        client_body_timeout 5s;
        keepalive_timeout 5s;
        add_header Cache-Control no-store always;
        add_header X-Content-Type-Options nosniff always;
        add_header X-Robots-Tag "noindex, nofollow" always;
        if ($host != {hostname}) {{ return 421; }}
        if ($arc_allowed = 0) {{ return 404; }}
        if ($http_upgrade != "") {{ return 400; }}
        if ($http_transfer_encoding != "") {{ return 400; }}
        if ($content_length !~ "^$|^0$") {{ return 400; }}
        location / {{
            proxy_pass http://127.0.0.1:8000;
            proxy_http_version 1.1;
            proxy_pass_request_headers off;
            proxy_pass_request_body off;
            proxy_set_header Host 127.0.0.1:8000;
            proxy_set_header Authorization $http_authorization;
            proxy_set_header X-Hesabix-Business-Id $http_x_hesabix_business_id;
            proxy_set_header X-Hesabix-Pbx-Id $http_x_hesabix_pbx_id;
            proxy_set_header Connection close;
            proxy_set_header Content-Length "";
            proxy_connect_timeout 2s;
            proxy_read_timeout 10s;
            proxy_send_timeout 5s;
            proxy_next_upstream off;
            proxy_redirect off;
            proxy_intercept_errors on;
            error_page 301 302 303 307 308 = @deny_redirect;
            proxy_hide_header Set-Cookie;
            proxy_hide_header Cache-Control;
        }}
        location @deny_redirect {{ return 403; }}
    }}
}}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hostname", required=True)
    parser.add_argument("--tls-dir", type=Path, required=True)
    parser.add_argument("--state-dir", type=Path, required=True)
    print(render(**vars(parser.parse_args())), end="")


if __name__ == "__main__":
    main()

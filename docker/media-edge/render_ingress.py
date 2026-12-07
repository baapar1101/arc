#!/usr/bin/env python3
"""Generate a dedicated non-root Nginx staging ingress (not a deployment).
Default listener is loopback. Only explicit local IPv4 bind addresses allowed.
The private upstream must present a DNS SAN arc-edge.internal in addition to
its loopback IP SAN; never disable upstream certificate verification.
"""
import argparse
import ipaddress
from pathlib import Path
import re

UUID=r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
DNS=r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*"


def render(*, business, hostname, bind, port, upstream_port, tls_dir, state_dir):
    if type(business) is not int or not 1<=business<=2147483647:
        raise ValueError("Explicit business required")
    if not isinstance(hostname,str) or not re.fullmatch(DNS,hostname) or len(hostname)>253:
        raise ValueError("Canonical DNS hostname required")
    address=ipaddress.IPv4Address(bind)
    if address.is_unspecified or address.is_multicast or address.is_link_local:
        raise ValueError("Explicit unicast bind address required")
    if any(type(p) is not int or not 1024<=p<=65535 for p in (port,upstream_port)) or port==upstream_port:
        raise ValueError("Distinct unprivileged ports required")
    for directory in (tls_dir,state_dir):
        if not re.fullmatch(r"/[a-zA-Z0-9_./-]+",str(directory)) or ".." in Path(directory).parts:
            raise ValueError("Safe absolute directory required")
    base=f"/api/v1/telephony/business/{business}/softphone"
    rules=[
        (r"GET|OPTIONS",base+r"/edge-status(?:\?session_id="+UUID+r")?"),
        (r"POST|OPTIONS",base+r"/(?:sessions|calls)"),
        (r"DELETE|OPTIONS",base+r"/sessions/"+UUID),
        (r"POST|OPTIONS",base+r"/sessions/"+UUID+r"/heartbeat"),
        (r"POST|OPTIONS",base+r"/calls/[1-9][0-9]{0,9}/(?:answer|dtmf|hangup)"),
        (r"GET|OPTIONS",base+r"/calls/[1-9][0-9]{0,9}/hangup-status/"+UUID+r"\?session_id="+UUID),
        # Preflight does not normally include the query in the route? It
        # carries the actual URL, so hangup status requires session_id here too.
        (r"GET",r"/ws/telephony/softphone"),
    ]
    allowed="\n".join(f'        "~^(?:{method}):{path}$" 1;' for method,path in rules)
    return f"""# Generated; dedicated process only, no automatic deployment.
worker_processes 1;
pid {state_dir}/nginx.pid;
error_log {state_dir}/error.log crit;
events {{ worker_connections 256; }}
http {{
    access_log off;
    server_tokens off;
    client_body_temp_path {state_dir}/body;
    proxy_temp_path {state_dir}/proxy;
    map "$request_method:$request_uri" $arc_allowed {{
        default 0;
{allowed}
    }}
    map $http_upgrade $arc_upgrade {{
        default "";
        ~*^websocket$ websocket;
    }}
    map $arc_upgrade $arc_connection {{
        default close;
        websocket upgrade;
    }}
    map $request_uri $arc_socket {{
        default 0;
        /ws/telephony/softphone 1;
    }}
    map "$arc_socket:$arc_upgrade" $arc_protocol_ok {{
        default 0;
        "0:" 1;
        "1:websocket" 1;
    }}
    server {{
        listen {address}:{port} ssl;
        server_name {hostname};
        ssl_certificate {tls_dir}/public.crt;
        ssl_certificate_key {tls_dir}/public.key;
        ssl_protocols TLSv1.2 TLSv1.3;
        ssl_session_tickets off;
        client_max_body_size 4k;
        client_header_timeout 10s;
        client_body_timeout 10s;
        keepalive_timeout 10s;
        add_header Strict-Transport-Security "max-age=86400" always;
        add_header X-Content-Type-Options nosniff always;
        if ($host != {hostname}) {{ return 421; }}
        if ($arc_allowed = 0) {{ return 404; }}
        if ($arc_protocol_ok = 0) {{ return 400; }}
        location / {{
            proxy_pass https://127.0.0.1:{upstream_port};
            proxy_http_version 1.1;
            proxy_ssl_server_name on;
            proxy_ssl_name arc-edge.internal;
            proxy_ssl_verify on;
            proxy_ssl_verify_depth 2;
            proxy_ssl_trusted_certificate {tls_dir}/edge-ca.crt;
            proxy_connect_timeout 3s;
            proxy_read_timeout 120s;
            proxy_send_timeout 10s;
            proxy_buffering off;
            proxy_request_buffering on;
            proxy_next_upstream off;
            proxy_redirect off;
            proxy_intercept_errors on;
            error_page 301 302 303 307 308 = @deny_redirect;
            proxy_set_header Host 127.0.0.1:{upstream_port};
            proxy_set_header Upgrade $arc_upgrade;
            proxy_set_header Connection $arc_connection;
            proxy_set_header Cookie "";
            proxy_set_header Forwarded "";
            proxy_set_header X-Forwarded-For "";
            proxy_set_header X-Forwarded-Host "";
            proxy_set_header X-Forwarded-Proto "";
            proxy_set_header X-Forwarded-Port "";
            proxy_set_header X-Real-IP "";
            proxy_hide_header Set-Cookie;
        }}
        location @deny_redirect {{
            add_header Cache-Control no-store always;
            return 403;
        }}
    }}
}}
"""


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--business",type=int,required=True)
    parser.add_argument("--hostname",required=True)
    parser.add_argument("--bind",default="127.0.0.1")
    parser.add_argument("--port",type=int,default=9443)
    parser.add_argument("--upstream-port",type=int,default=8443)
    parser.add_argument("--tls-dir",type=Path,required=True)
    parser.add_argument("--state-dir",type=Path,required=True)
    print(render(**vars(parser.parse_args())),end="")


if __name__=="__main__":
    main()

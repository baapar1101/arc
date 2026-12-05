# ARC TLS ingress — staging only

The private gateway remains bound to 127.0.0.1. Generate a dedicated Nginx
configuration (not a modification of the existing production proxy):

```sh
python3 docker/media-edge/render_ingress.py --business 201 --hostname edge.example.invalid \
  --tls-dir /etc/arc-ingress/tls --state-dir /var/lib/arc-ingress > /tmp/arc-ingress.conf
nginx -t -c /tmp/arc-ingress.conf
```

Use the real authorized staging business ID and DNS hostname instead of these
examples. Default bind is 127.0.0.1:9443; an externally reachable staging
interface requires explicit --bind and network firewall approval. Do not bind
the private gateway to a public interface. An existing external load balancer
or firewall may route public 443 to the dedicated staging listener.

Required TLS files: public.crt (full chain with public hostname SAN), public.key
(private, least permissions), edge-ca.crt (trusted private upstream CA).
The upstream certificate must contain both DNS:arc-edge.internal and
IP:127.0.0.1 SANs. Do not disable verification; if the current certificate
lacks the DNS SAN, provision a new staging certificate first.

Create the state directory and body/proxy subdirectories, writable only by
the dedicated service user. Keep certificate keys readable only by the
appropriate process. The proxy exposes only scoped softphone REST/WSS paths;
health, connector authentication, grants, and multiplexing stay internal.
Set ARC_EDGE_BROWSER_ORIGIN to the exact HTTPS UI origin separately.
Origin is not authentication, and native requests still require valid
credentials. Disable any upstream automatic retry. Do not log API keys,
media tickets, query strings, or WebSocket payloads.

No DNS, firewall, public certificate, or production configuration is changed
by this generator. The CI fixture uses disposable certificates and a synthetic
upstream; it is not evidence of production PBX or browser readiness.

"""In-process, one-use credential resolver for dispatcher evidence.

The trusted authentication host supplies snapshots after capture_client and
capture_connector. This registry accepts no raw credentials or remote requests.
The lifecycle validates fresh database rows before claiming a fence.
"""
import asyncio


class CredentialHostRegistry:
    def __init__(self, *, hub, store, session_factory, business_id, pbx_id, recycle=False):
        if any(type(v) is not int or v<1 for v in (business_id,pbx_id)):
            raise ValueError("Invalid credential scope")
        self.hub,self.store,self.session_factory = hub,store,session_factory
        self.scope = (business_id,pbx_id)
        self._loop = asyncio.get_running_loop()
        if type(recycle) is not bool:
            raise ValueError("Invalid credential recycling policy")
        self._limit = 64 if recycle else 4
        self._seen_audio = set()
        self._seen_bridges = set()
        self._prepared = {}
        self._seen = set()
        self._closed = False
        self._clients = {}
        self._connector = None
        self._attached = False

    def _owner(self):
        if asyncio.get_running_loop() is not self._loop:
            raise RuntimeError("Credential registry requires owner loop")

    def attach(self):
        """Explicit opt-in on one in-process MediaHub; no environment switch."""
        self._owner()
        if self._closed or self._attached:
            raise ValueError("Credential registry cannot attach")
        self.hub.attach_credential_registry(self)
        self._attached = True

    def applies(self,business_id,pbx_id):
        return self._attached and not self._closed and self.scope==(business_id,pbx_id)

    def remember_client(self,link,snapshot):
        from app.services.telephony.gateway_credentials import ClientHandshake
        self._owner()
        if (not isinstance(snapshot,ClientHandshake)
                or not self.applies(link.business_id,link.pbx_id)
                or (snapshot.business_id,snapshot.pbx_id,snapshot.session_id,snapshot.user_id)!=
                   (link.business_id,link.pbx_id,link.session_id,link.user_id)
                or self.hub.get_client(link.session_id) is not link):
            return False
        self._clients = {sid:item for sid,item in self._clients.items()
                         if self.hub.get_client(sid) is item[0]}
        if link.session_id not in self._clients and len(self._clients)>=4:
            return False
        self._clients[link.session_id] = (link,snapshot)
        return True

    def remember_connector(self,link,snapshot):
        from app.services.telephony.gateway_credentials import ConnectorHandshake
        self._owner()
        if (not isinstance(snapshot,ConnectorHandshake)
                or not self.applies(link.business_id,link.pbx_id)
                or (snapshot.business_id,snapshot.pbx_id)!=self.scope
                or not self.hub.owns_tunnel_socket(link.business_id,link.pbx_id,
                                                   link.tunnel_id,link.websocket)):
            return False
        self._connector = (link,snapshot)
        return True

    def connector_ready(self):
        self._owner()
        if not self.applies(*self.scope) or self._connector is None:
            return False
        link,_ = self._connector
        return (self.hub.owns_tunnel_socket(*self.scope,link.tunnel_id,link.websocket)
                and self.hub.tunnel_online(self.scope[1]))

    def forget_client(self,link):
        self._owner()
        item = self._clients.get(link.session_id)
        if item and item[0] is link:
            self._clients.pop(link.session_id,None)

    def forget_connector(self,link):
        self._owner()
        if self._connector and self._connector[0] is link:
            self._connector = None

    def _prepare_live(self,key):
        from app.services.telephony.gateway_credentials import ClientCredential,ConnectorCredential
        if not self._attached or key[:2]!=self.scope or key in self._seen:
            return False
        capture = self.hub.capture_active_bridge(key[2])
        if not capture or self._key(capture[0])!=key:
            return False
        obs,link,tunnel,_ = capture
        item = self._clients.get(obs.session_id)
        connector = self._connector
        if not item or item[0] is not link or not connector or connector[0] is not tunnel:
            return False
        client = item[1]
        return self.prepare(capture,
            ClientCredential(obs,client.key_id,client.key_hash,client.media_ticket_hash),
            ConnectorCredential(obs,connector[1].token_hash))

    @staticmethod
    def _key(obs):
        return obs.business_id,obs.pbx_id,obs.session_id,obs.call_id,obs.audio_uuid

    def prepare(self,capture,client,connector):
        from app.services.telephony.gateway_credentials import ClientCredential,ConnectorCredential
        from app.services.telephony.gateway_lifecycle_host import CredentialBoundLifecycle
        self._owner()
        obs = capture[0]
        key = self._key(obs)
        if (self._closed or len(self._seen)>=self._limit or len(self._prepared)>=4 or key in self._seen
                or obs.audio_uuid in self._seen_audio or obs.bridge_id in self._seen_bridges
                or key[:2]!=self.scope
                or not isinstance(client,ClientCredential)
                or not isinstance(connector,ConnectorCredential)
                or client.observation!=obs or connector.observation!=obs
                or not self.hub.active_bridge_capture_is_current(capture)):
            return False
        self._seen.add(key)
        self._seen_audio.add(obs.audio_uuid)
        self._seen_bridges.add(obs.bridge_id)
        self._prepared[key] = CredentialBoundLifecycle(
            self.hub,capture,client,connector,self.store,self.session_factory)
        return True

    def begin_evidence_join(self,evidence):
        """Bounded retry only against the socket owners present at first sight."""
        self._owner()
        key = tuple(evidence[k] for k in ("business_id","pbx_id","session_id","call_id","audio_uuid"))
        if (not self.applies(*key[:2]) or key in self._seen or key[-1] in self._seen_audio
                or len(self._seen)>=self._limit):
            return None
        pins = self.hub.capture_evidence_links(*key)
        if pins is None:
            return None
        link,tunnel,bridge = pins
        def attempt():
            nonlocal bridge
            current = self.hub.capture_evidence_links(*key)
            if (not self.applies(*key[:2]) or not current or current[0] is not link
                    or current[1] is not tunnel
                    or (bridge is not None and current[2] is not bridge)):
                return False
            if bridge is None:
                bridge = current[2]
            capture = self.hub.capture_active_bridge(key[2])
            if capture is None:
                return None
            if (self._key(capture[0])!=key or capture[1] is not link
                    or capture[2] is not tunnel):
                return False
            host = self.resolve(evidence)
            if host is not None and (host.capture[1] is not link
                    or host.capture[2] is not tunnel or host.capture[3] is not capture[3]):
                return False
            return host
        return attempt

    def resolve(self,evidence):
        self._owner()
        if self._closed:
            return None
        key = tuple(evidence[k] for k in ("business_id","pbx_id","session_id","call_id","audio_uuid"))
        if key not in self._prepared:
            self._prepare_live(key)
        host = self._prepared.pop(key,None)
        if host is None or not self.hub.active_bridge_capture_is_current(host.capture):
            return None
        return host

    def close(self):
        self._owner()
        self._closed = True
        self._prepared.clear()
        self._clients.clear()
        self._connector = None
        if self._attached:
            self.hub.detach_credential_registry(self)
            self._attached = False

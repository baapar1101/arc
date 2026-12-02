"""In-process, one-use credential resolver for dispatcher evidence.

The trusted authentication host supplies snapshots after capture_client and
capture_connector. This registry accepts no raw credentials or remote requests.
The lifecycle validates fresh database rows before claiming a fence.
"""
import asyncio


class CredentialHostRegistry:
    def __init__(self, *, hub, store, session_factory, business_id, pbx_id):
        if any(type(v) is not int or v<1 for v in (business_id,pbx_id)):
            raise ValueError("Invalid credential scope")
        self.hub,self.store,self.session_factory = hub,store,session_factory
        self.scope = (business_id,pbx_id)
        self._loop = asyncio.get_running_loop()
        self._prepared = {}
        self._seen = set()
        self._closed = False

    def _owner(self):
        if asyncio.get_running_loop() is not self._loop:
            raise RuntimeError("Credential registry requires owner loop")

    @staticmethod
    def _key(obs):
        return obs.business_id,obs.pbx_id,obs.session_id,obs.call_id,obs.audio_uuid

    def prepare(self,capture,client,connector):
        from app.services.telephony.gateway_credentials import ClientCredential,ConnectorCredential
        from app.services.telephony.gateway_lifecycle_host import CredentialBoundLifecycle
        self._owner()
        obs = capture[0]
        key = self._key(obs)
        if (self._closed or len(self._seen)>=4 or key in self._seen
                or key[:2]!=self.scope
                or not isinstance(client,ClientCredential)
                or not isinstance(connector,ConnectorCredential)
                or client.observation!=obs or connector.observation!=obs
                or not self.hub.active_bridge_capture_is_current(capture)):
            return False
        self._seen.add(key)
        self._prepared[key] = CredentialBoundLifecycle(
            self.hub,capture,client,connector,self.store,self.session_factory)
        return True

    def resolve(self,evidence):
        self._owner()
        if self._closed:
            return None
        key = tuple(evidence[k] for k in ("business_id","pbx_id","session_id","call_id","audio_uuid"))
        host = self._prepared.pop(key,None)
        if host is None or not self.hub.active_bridge_capture_is_current(host.capture):
            return None
        return host

    def close(self):
        self._owner()
        self._closed = True
        self._prepared.clear()

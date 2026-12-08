import unittest
import json
from unittest.mock import patch
import arc_live_cors_probe as p


def fixture(secret, method, path, origin):
    headers = [('Cache-Control','no-store')]
    if method == 'GET' and path == '/__arc/platform':
        headers.append(('Vary','Origin'))
        if origin == p.UI:
            headers.append(('Access-Control-Allow-Origin',p.UI))
        body = dict(service='arc-api', source=p.SOURCE, source_origin='build_receipt', runtime='python-container', mode='isolated-platform-preview', business_api_enabled=False, database_verified=False, ws_probe_enabled=False, production_ready=False, blob_roundtrip='not_requested')
        return 200, headers, json.dumps(body).encode()
    return 503, headers, b'{"code":"ARC_PLATFORM_PREVIEW_ONLY","success":false}'


class ProbeTests(unittest.TestCase):
    def test_nine_cases(self):
        results = p.probe('fixture',fixture)
        self.assertEqual(len(results),9)
        self.assertTrue(all(r['passed'] for r in results))
    def test_duplicate_cors_rejected(self):
        s,h,b = fixture('x',*p.CASES[0][1:4])
        self.assertFalse(p.verify(p.CASES[0],(s,h+[('Access-Control-Allow-Origin',p.UI)],b))['passed'])
    def test_wildcard_rejected(self):
        s,h,b = fixture('x',*p.CASES[1][1:4])
        self.assertFalse(p.verify(p.CASES[1],(s,h+[('Access-Control-Allow-Origin','*')],b))['passed'])
    def test_wrong_source(self):
        s,h,b = fixture('x',*p.CASES[0][1:4])
        d=json.loads(b); d['source']='0'*40
        self.assertFalse(p.verify(p.CASES[0],(s,h,json.dumps(d).encode()))['passed'])
    def test_auth_page_not_success(self):
        self.assertFalse(p.verify(p.CASES[0],(401,[],b'<html>login</html>'))['passed'])
    def test_redirect_not_success(self):
        self.assertFalse(p.verify(p.CASES[0],(302,[('Location','https://example.invalid')],b''))['passed'])
    def test_transport_failure_redacted(self):
        def fail(*args): raise ValueError('secret-fixture')
        results=p.probe('secret-fixture',fail)
        self.assertFalse(any(r['passed'] for r in results))
        self.assertNotIn('secret-fixture',json.dumps(results))
    def test_missing_approval_no_request(self):
        with patch.dict(p.os.environ,{},clear=True),patch.object(p,'probe') as probe:
            self.assertEqual(p.main(),1); probe.assert_not_called()

if __name__=='__main__': unittest.main()

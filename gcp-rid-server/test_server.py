import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

tmpdir = tempfile.mkdtemp(prefix="findrid_test_")
os.environ["FINDRID_DB"] = os.path.join(tmpdir, "rid.db")
os.environ["FINDRID_ADMIN_USER"] = "findrid"
os.environ["FINDRID_ADMIN_PASS"] = "FindRidTest#2026"

import server  # noqa: E402


class FindRidServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server.STORE = server.Store(os.environ["FINDRID_DB"])
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.RidHandler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def _req(self, method, path, body=None, token=None):
        url = f"http://127.0.0.1:{self.port}{path}"
        headers = {}
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if token:
            headers["x-token"] = token
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8"))

    def test_full_4g_and_app_flow(self):
        # 1. Health
        code, res = self._req("GET", "/api/health")
        self.assertEqual(code, 200)
        self.assertEqual(res["status"], "ok")

        # 2. Unauthorized blocked
        code, res = self._req("GET", "/api/map/snapshot")
        self.assertEqual(code, 401)
        self.assertEqual(res["code"], 10401)

        # 3. Login (4G firmware & App)
        code, res = self._req(
            "POST",
            "/api/auth/login",
            {"username": "findrid", "password": "FindRidTest#2026", "client_type": "mp"},
        )
        self.assertEqual(code, 200)
        token = res["token"]
        self.assertGreater(len(token), 16)

        # 4. 4G Heartbeat
        code, res = self._req(
            "POST",
            "/api/devices/RID-H589-01/heartbeat",
            {"lat": 30.123456, "lon": 120.123456, "lat_wgs84": 30.125, "lon_wgs84": 120.119, "battery": 88},
            token=token,
        )
        self.assertEqual(code, 200)
        self.assertTrue(res["ok"])

        # 5. 4G RID batch upload
        code, res = self._req(
            "POST",
            "/api/rid/upload",
            {
                "detector_sn": "RID-H589-01",
                "model": "H589",
                "fw_version": "V1.0.0-4G",
                "batch_id": "RID-H589-01_1",
                "records": [
                    {
                        "ua_id": "1581F5FJD2390001",
                        "ua_type": 2,
                        "lat": 30.124,
                        "lon": 120.124,
                        "lat_wgs84": 30.126,
                        "lon_wgs84": 120.120,
                        "alt": 85.5,
                        "speed": 7.2,
                        "rssi": -68,
                        "device_ts": 1795800000,
                    }
                ],
            },
            token=token,
        )
        self.assertEqual(code, 200)
        self.assertEqual(res["accepted"], 1)

        # 6. App /map/snapshot
        code, snap = self._req("GET", "/api/map/snapshot?aging_minutes=30", token=token)
        self.assertEqual(code, 200)
        self.assertEqual(len(snap["detectors"]), 1)
        self.assertTrue(snap["detectors"][0]["online"])
        self.assertEqual(len(snap["targets"]), 1)
        self.assertEqual(snap["targets"][0]["ua_id"], "1581F5FJD2390001")

        # 7. App /records & /track
        code, recs = self._req("GET", "/api/records?page=1&page_size=20", token=token)
        self.assertEqual(code, 200)
        self.assertEqual(recs["total"], 1)
        code, trk = self._req("GET", "/api/track?sn=RID-H589-01&ua_id=1581F5FJD2390001&limit=80", token=token)
        self.assertEqual(code, 200)
        self.assertEqual(len(trk["points"]), 1)


if __name__ == "__main__":
    unittest.main()

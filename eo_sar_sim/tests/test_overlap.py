"""Overlap analysis of the KML import wizard (simulator/overlap.py) and its endpoint."""
import json, os, sys, threading, unittest, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, ROOT)
from simulator.overlap import analyse, area_km2, intersection_km2


def sq(la, lo, d): return [[la - d, lo - d], [la - d, lo + d], [la + d, lo + d], [la + d, lo - d]]


def feat(i, poly, cat="Maritime"): return dict(id=i, attrs=dict(AOI_ID=i, AOI_Name=i, Category=cat), poly=poly)


class Geometry(unittest.TestCase):
    def test_area_equal_area_projection(self):
        self.assertAlmostEqual(area_km2(sq(0, 0, 0.5)), 111.195 ** 2, delta=15)          # 1x1 degree at the equator
        self.assertAlmostEqual(area_km2(sq(60, 0, 0.5)) / area_km2(sq(0, 0, 0.5)), 0.5, delta=0.01)

    def test_intersections(self):
        a = sq(0, 0, 0.5)
        self.assertAlmostEqual(intersection_km2(a, sq(0, 0.5, 0.5)) / area_km2(a), 0.5, places=6)       # convex: exact
        self.assertEqual(intersection_km2(a, sq(5, 5, 0.5)), 0.0)
        L = [[0, 0], [0, 2], [1, 2], [1, 1], [2, 1], [2, 0]]; L2 = [[q[0], q[1] + 0.5] for q in L]          # two concave shapes: grid estimate
        exact = area_km2([[0, 0.5], [0, 2], [1, 2], [1, 1], [2, 1], [2, 0.5]])
        self.assertAlmostEqual(intersection_km2(L, L2) / exact, 1.0, delta=0.02)


class Classification(unittest.TestCase):
    def setUp(self):
        self.ex = [feat("BIG", sq(26, 56, 1.0)), feat("OMAN", sq(23, 60, 1.0)), feat("SITE", sq(10, 10, 0.02))]

    def run_(self, new): return {r["id"]: r for r in analyse([dict(attrs=f["attrs"], poly=f["poly"]) for f in new], self.ex, "Disaster Monitoring", 5000)["rows"]}

    def test_cases_and_suggestions(self):
        r = self.run_([feat("DUP", sq(26, 56, 1.0)), feat("PORT", sq(26.2, 56.2, 0.02)), feat("PART", sq(23, 61.2, 1.0)), feat("FAR", sq(-40, -120, 0.2)),
                       feat("SITE", sq(-45, -110, 0.02)), feat("WRAP", sq(10, 10, 0.5)), feat("FAR2", sq(-40, -120, 0.2))])
        self.assertEqual((r["DUP"]["rel"], r["DUP"]["action"]), ("duplicate", "discard"))
        self.assertEqual((r["PORT"]["rel"], r["PORT"]["action"], r["PORT"]["hits"][0]["id"]), ("inside", "keep_child", "BIG"))
        self.assertEqual(r["PART"]["rel"], "partial"); self.assertAlmostEqual(r["PART"]["hits"][0]["share_new"], 0.4, delta=0.01)
        self.assertEqual((r["FAR"]["rel"], r["FAR"]["action"]), ("none", "keep"))
        self.assertEqual((r["SITE"]["rel"], r["SITE"]["id_clash"]), ("id", True))
        self.assertEqual(r["WRAP"]["rel"], "contains")
        self.assertEqual((r["FAR2"]["rel"], r["FAR2"]["hits"][0]["id"]), ("duplicate", "(file) FAR"))          # duplicate inside the same file

    def test_coverage_inside_coverage_is_discarded(self):
        r = self.run_([feat("SUB", sq(26, 56, 0.6))])
        self.assertEqual((r["SUB"]["rel"], r["SUB"]["action"]), ("inside", "discard"))


class Endpoint(unittest.TestCase):
    def test_endpoint_needs_token_and_answers(self):
        import web_ui
        srv = web_ui.ThreadingHTTPServer(("127.0.0.1", 0), web_ui.H); port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start(); base = f"http://127.0.0.1:{port}"
        try:
            body = json.dumps(dict(new=[dict(attrs={"AOI_ID": "N"}, poly=sq(0, 0, 0.1))], existing=[dict(id="E", attrs={}, poly=sq(0, 0, 0.1))])).encode()
            def post(h):
                rq = urllib.request.Request(base + "/api/aoi/overlaps", data=body, method="POST", headers=h)
                try:
                    with urllib.request.urlopen(rq, timeout=20) as x: return x.status, json.loads(x.read())
                except urllib.error.HTTPError as e: return e.code, None
            self.assertEqual(post({"Content-Type": "application/json"})[0], 403)
            st, r = post({"Content-Type": "application/json", "X-CSRF-Token": web_ui.TOKEN, "Origin": base})
            self.assertEqual(st, 200); self.assertEqual(r["rows"][0]["rel"], "duplicate")
        finally: srv.shutdown(); srv.server_close()


if __name__ == "__main__": unittest.main(verbosity=2)

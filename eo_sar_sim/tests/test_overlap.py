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
        self.ex = [feat("BIG", sq(26, 56, 1.0), "Intelligence"), feat("OMAN", sq(23, 60, 1.0)), feat("SITE", sq(10, 10, 0.02))]

    def run_(self, new): return {r["id"]: r for r in analyse([dict(attrs=f["attrs"], poly=f["poly"]) for f in new], self.ex, "Disaster Monitoring", 5000)["rows"]}

    def test_duplicate_needs_85pct_of_both(self):
        r = self.run_([feat("DUP", sq(26, 56, 1.0), "Intelligence"), feat("ALMOST", sq(26, 56, 0.93), "Intelligence")])
        self.assertEqual((r["DUP"]["status"], r["DUP"]["action"]), ("duplicate", "discard"))
        self.assertEqual(r["ALMOST"]["hits"][0]["rel"], "duplicate")          # 100% of the new one and ~86.5% of the existing: both >= 85%
        self.assertEqual(self.run_([feat("INNER", sq(26, 56, 0.9), "Intelligence")])["INNER"]["hits"][0]["rel"], "inside")              # 100% of the new one but 81% of the existing: inside, not duplicate
        r = self.run_([feat("SMALLER", sq(26, 56, 0.8), "Intelligence")])        # 64% of the existing
        self.assertEqual((r["SMALLER"]["hits"][0]["rel"], r["SMALLER"]["status"], r["SMALLER"]["action"]), ("inside", "decide", ""))

    def test_category_decides(self):
        r = self.run_([feat("BASE", sq(26.2, 56.2, 0.02), "Military"), feat("ISITE", sq(26.3, 56.3, 0.02), "Intelligence"), feat("NOCAT", sq(26.1, 56.1, 0.02), "")])
        self.assertEqual((r["BASE"]["status"], r["BASE"]["action"]), ("compatible", "keep"))               # military inside intelligence: fine
        self.assertEqual((r["ISITE"]["status"], r["ISITE"]["action"], r["ISITE"]["suggested"]), ("decide", "", "keep_child"))
        self.assertEqual(r["NOCAT"]["status"], "decide")                                                    # no category yet: ask
        r = self.run_([feat("DUPX", sq(26, 56, 1.0), "Military")])                                          # same area, other category: ask
        self.assertEqual((r["DUPX"]["status"], r["DUPX"]["action"]), ("decide", ""))

    def test_other_cases(self):
        r = self.run_([feat("PART", sq(23, 61.2, 1.0)), feat("FAR", sq(-40, -120, 0.2)), feat("SITE", sq(-45, -110, 0.02)),
                       feat("WRAP", sq(10, 10, 0.5)), feat("FAR2", sq(-40, -120, 0.2)), feat("EDGE", sq(23, 61.9, 1.0))])
        self.assertEqual((r["PART"]["hits"][0]["rel"], r["PART"]["status"]), ("partial", "partial")); self.assertAlmostEqual(r["PART"]["hits"][0]["share_new"], 0.4, delta=0.01)
        self.assertEqual((r["FAR"]["status"], r["FAR"]["action"]), ("none", "keep"))
        self.assertEqual((r["SITE"]["status"], r["SITE"]["id_clash"]), ("id", True))
        self.assertEqual((r["WRAP"]["hits"][0]["rel"], r["WRAP"]["status"], r["WRAP"]["action"]), ("contains", "decide", ""))
        self.assertEqual((r["FAR2"]["status"], r["FAR2"]["hits"][0]["id"]), ("duplicate", "(file) FAR"))   # duplicate inside the same file

    def test_coverage_inside_coverage_same_category(self):
        r = self.run_([feat("SUB", sq(26, 56, 0.6), "Intelligence")])
        self.assertEqual((r["SUB"]["status"], r["SUB"]["suggested"]), ("decide", "discard"))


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
            self.assertEqual(st, 200); self.assertEqual(r["rows"][0]["status"], "duplicate")
        finally: srv.shutdown(); srv.server_close()


if __name__ == "__main__": unittest.main(verbosity=2)

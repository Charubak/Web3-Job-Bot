"""Offline coverage for the bounded OKX Greenhouse index/detail adapter."""
import unittest
from unittest.mock import patch
import httpx
import boards
import source_health

BASE = "https://boards-api.greenhouse.io/v1/boards/okx/jobs"


def row(pid, title="Growth Marketing Manager", loc="Remote"):
    return {"id": pid, "title": title, "location": {"name": loc},
            "absolute_url": f"https://job-boards.greenhouse.io/okx/jobs/{pid}"}


def reply(payload, status=200):
    return httpx.Response(status, json=payload, request=httpx.Request("GET", BASE))


class GreenhouseLargeBoardTests(unittest.TestCase):
    def test_lean_index_only_requests_target_details_and_preserves_original_age(self):
        target = row(1)
        detail = dict(target, content="<p>Own growth strategy. Must reside in Canada.</p>",
                      first_published="2026-10-01T00:00:00Z",
                      updated_at="2026-12-28T00:00:00Z",
                      location={"name":"Canada"})
        with patch("boards._get", side_effect=[
                reply({"jobs":[target,row(2,"Software Engineer")], "meta":{"total":2}}), reply(detail)]) as get:
            jobs = boards._fetch_greenhouse_one("okx","OKX")
        self.assertEqual([call.args[0] for call in get.call_args_list],[BASE,BASE+"/1"])
        self.assertEqual(get.call_args_list[0].kwargs["params"], {"content":"false"})
        self.assertEqual(len(jobs),1)
        j=jobs[0]
        self.assertEqual(j.url,target["absolute_url"])
        self.assertEqual(j.id,boards._make_id(j.url))
        self.assertEqual(j.posted,"2026-10-01T00:00:00Z")
        self.assertEqual(j.location,"Remote; Canada")
        self.assertIn("Must reside in Canada", j.description)
        self.assertTrue(j.current_open_verified)

    def test_access_denial_stops_and_partial_results_remain(self):
        rows=[row(1),row(2),row(3)]
        detail=dict(rows[0],content="<p>Own growth strategy.</p>")
        def fetch_greenhouse():
            return boards._fetch_greenhouse_one("okx","OKX")
        source_health.reset()
        with patch("boards._get",side_effect=[reply({"jobs":rows}),reply(detail),reply({},429)]) as get:
            jobs=source_health.run_source(fetch_greenhouse)
        self.assertEqual(len(jobs),1)
        self.assertEqual(get.call_count,3)
        data=source_health.snapshot()[0]
        self.assertEqual(data["status"],"partial")
        self.assertIn("bounded_greenhouse_access_stop",data["warnings"])

    def test_cap_is_reported_and_invalid_detail_never_open(self):
        rows=[row(1),row(2)]
        def fetch_greenhouse():
            return boards._fetch_greenhouse_one("okx","OKX")
        source_health.reset()
        with patch("boards.MAX_GREENHOUSE_DETAIL_REQUESTS",1), patch("boards._get",side_effect=[
             reply({"jobs":rows}),reply(dict(rows[1],content="Other requisition"))]) as get:
            self.assertEqual(source_health.run_source(fetch_greenhouse),[])
        self.assertEqual(get.call_count,2)
        data=source_health.snapshot()[0]
        self.assertEqual(data["status"],"unavailable")
        self.assertIn("bounded_greenhouse_detail_cap",data["warnings"])

if __name__=="__main__":
    unittest.main()

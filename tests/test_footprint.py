"""Max Footprint: accounts are found by each site's own rule and scored 0-100, breaches come back as names and dates
only, a phone number gives country, carrier and line type (never who owns it), a person search stops at signs of a
child and needs a purpose, domains are checked only when ticked as the owner's, and the whole screen sits behind Max
mode and the BugHunter consent."""
from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from typing import Any

import footprint
from footprint_actions import FootprintActions

SITES = {
    "Codeberg": {"url": "https://codeberg.org/{}", "errorType": "status_code"},
    "Forum": {"url": "https://forum.example/u/{}", "errorType": "message", "errorMsg": "No such user"},
    "Moved": {"url": "https://moved.example/{}", "errorType": "response_url"},
    "Strict": {"url": "https://strict.example/{}", "errorType": "status_code", "regexCheck": "^[a-z]{3,8}$"},
    "Adult": {"url": "https://nsfw.example/{}", "errorType": "status_code", "isNSFW": True},
}


class FakeWeb:
    """A tiny internet: url -> (status, final url, body). Everything else is a 404."""

    def __init__(self, pages: dict[str, tuple[int, str, str] | Any]) -> None:
        self.pages, self.asked = pages, []

    def __call__(self, url: str, headers: dict[str, str] | None = None) -> tuple[int, str, str]:
        self.asked.append(url)
        page = self.pages.get(url)
        if page is None:
            return 404, url, ""
        if isinstance(page, tuple):
            return page
        return 200, url, page if isinstance(page, str) else json.dumps(page)


class AccountTests(unittest.TestCase):
    def test_each_site_is_checked_by_its_own_rule(self) -> None:
        web = FakeWeb({"https://codeberg.org/ada": "Ada Lovelace's repos",
                       "https://forum.example/u/ada": "No such user",
                       "https://moved.example/ada": (200, "https://moved.example/", "home")})
        self.assertIsNotNone(footprint.check_site(SITES["Codeberg"], "ada", web))
        self.assertIsNone(footprint.check_site(SITES["Forum"], "ada", web), "the site's 'no such user' text")
        self.assertIsNone(footprint.check_site(SITES["Moved"], "ada", web), "redirected away: no profile")
        self.assertIsNone(footprint.check_site(SITES["Strict"], "a.b", web), "the site's own handle rule")
        self.assertNotIn("https://strict.example/a.b", web.asked, "a handle the site can't have isn't even asked")

    def test_only_https_is_ever_fetched(self) -> None:
        self.assertEqual(footprint.fetch("file:///etc/passwd"), (0, "file:///etc/passwd", ""))
        self.assertEqual(footprint.fetch("http://example.com/")[0], 0)

    def test_adult_sites_are_left_out_of_the_list(self) -> None:
        cache = Path(tempfile.mkdtemp()) / "sites.json"
        sites = footprint.load_sites(cache, FakeWeb({footprint.SITES_URL: {"$schema": "x", **SITES}}))
        self.assertNotIn("Adult", sites)
        self.assertNotIn("$schema", sites)
        self.assertIn("Codeberg", footprint.load_sites(cache, FakeWeb({})), "cached for a week")

    def test_confidence_from_how_the_handle_was_found_and_what_the_page_shows(self) -> None:
        self.assertEqual(footprint.score("ada", "ada", "exact", "", [], [])[0], 60)
        self.assertEqual(footprint.score("ada", "ada", "exact", "Ada Lovelace", ["Ada", "Lovelace"], [])[0], 85)
        self.assertEqual(footprint.score("adal", "ada.l", "variant", "see ada@x.org", [], ["ada@x.org"])[0], 50)
        self.assertEqual(footprint.score("adalovelace", "Ada Lovelace", "from name", "", ["Ada", "Lovelace"], [])[0], 25)
        self.assertLessEqual(footprint.score("a", "a", "exact", "a b x", ["a", "b"], ["x"])[0], 100)

    def test_aliases_and_handles_from_a_name(self) -> None:
        self.assertEqual(footprint.aliases("@ada.love"), ["ada.love", "adalove", "ada_love"])
        self.assertEqual(footprint.name_usernames("Ada Lovelace"), ["adalovelace", "ada.lovelace", "ada_lovelace", "alovelace"])

    def test_what_the_input_is(self) -> None:
        self.assertEqual([footprint.kind_of(text) for text in ("ada@x.org", "+1 (555) 123-4567", "ada_l", "Ada Lovelace")],
                         ["email", "phone", "username", "name"])
        with self.assertRaises(footprint.Refused):
            footprint.kind_of("12 Main Street, Springfield")


class GuardrailTests(unittest.TestCase):
    def test_breaches_are_names_and_dates_only(self) -> None:
        web = FakeWeb({"https://api.xposedornot.com/v1/check-email/ada%40x.org": {"breaches": [["Adobe", "Canva"]]},
                       "https://api.xposedornot.com/v1/breaches": {"exposedBreaches": [
                           {"breachID": "Adobe", "breachedDate": "2013-10-04T00:00:00", "exposedData": ["Passwords"],
                            "passwordRisk": "hard", "exposureDescription": "leaked stuff"}]}})
        found = footprint.breaches("ada@x.org", web)
        self.assertEqual([(item.name, item.date) for item in found], [("Adobe", "2013-10-04"), ("Canva", "")])
        self.assertEqual(set(vars(found[0])), {"name", "date"}, "nothing about what leaked")

    def test_a_phone_number_gives_country_carrier_and_line_type_never_an_owner(self) -> None:
        info = footprint.phone_info("+44 7400 123456")
        self.assertEqual(set(info), {"valid", "country", "carrier", "line"})
        self.assertEqual((info["country"], info["line"]), ("United Kingdom", "mobile"))
        result = footprint.person_search("+44 7400 123456", footprint.PURPOSES[0], SITES, FakeWeb({}))
        self.assertEqual(result.accounts, [])
        self.assertIn(footprint.NO_REVERSE_PHONE, result.notes)

    def test_a_person_search_stops_at_signs_of_a_child_and_keeps_nothing(self) -> None:
        web = FakeWeb({"https://codeberg.org/ada_l": "hi im 14 and i like minecraft"})
        result = footprint.person_search("ada_l", footprint.PURPOSES[0], SITES, web)
        self.assertEqual((result.stopped, result.accounts), (footprint.CHILD_STOP, []))
        self.assertEqual(result.as_dict()["graph"]["nodes"][1:], [])
        for text, minor in (("I'm 34, dad of two", False), ("Class of 2029", True), ("8th grade", True),
                            ("Class of 2010", False), ("17 y/o", True), ("I'm 5 ft 9", False)):
            self.assertEqual(footprint.points_to_a_child([text], date(2026, 12, 6)), minor, text)

    def test_a_person_search_needs_a_purpose(self) -> None:
        with self.assertRaisesRegex(footprint.Refused, "why"):
            footprint.person_search("ada_l", "curious", SITES, FakeWeb({}))

    def test_a_person_search_finds_scored_accounts_and_no_fix_list(self) -> None:
        web = FakeWeb({"https://codeberg.org/adalovelace": "Ada Lovelace", "https://forum.example/u/alovelace": "hello"})
        result = footprint.person_search("Ada Lovelace", footprint.PURPOSES[2], SITES, web)
        self.assertEqual([(item.site, item.confidence) for item in result.accounts], [("Codeberg", 50), ("Forum", 25)])
        data = result.as_dict()
        self.assertEqual((data["purpose"], data["checklist"]), (footprint.PURPOSES[2], []))
        self.assertNotIn("first archived", json.dumps(data), "no history of another person's profiles")


class SelfAuditTests(unittest.TestCase):
    def web(self) -> FakeWeb:
        dns = lambda name, kind: f"https://cloudflare-dns.com/dns-query?name={name}&type={kind}"  # noqa: E731
        return FakeWeb({
            "https://codeberg.org/ada": "Ada",
            dns("ada.dev", "A"): {"Answer": [{"data": "203.0.113.7"}]},
            dns("ada.dev", "MX"): {"Answer": [{"data": "10 mail.ada.dev."}]},
            dns("ada.dev", "TXT"): {"Answer": [{"data": "\"v=spf1 -all\""}]},
            dns("7.113.0.203.zen.spamhaus.org", "A"): {"Answer": [{"data": "127.255.255.254"}]},
            dns("7.113.0.203.bl.spamcop.net", "A"): {"Answer": [{"data": "127.0.0.2"}]},
            "https://rdap.org/domain/ada.dev": {"events": [{"eventAction": "registration", "eventDate": "2019-02-01T00:00Z"},
                                                           {"eventAction": "expiration", "eventDate": "2027-01-01T00:00Z"}]},
            "https://crt.sh/?q=%25.ada.dev&output=json": [{"name_value": "ada.dev\nwww.ada.dev\n*.ada.dev",
                                                            "not_before": "2019-03-01T00:00:00"}],
            "https://internetdb.shodan.io/203.0.113.7": {"ports": [443, 3389], "vulns": ["CVE-2019-0708"]},
            "https://web.archive.org/cdx/search/cdx?url=https%3A%2F%2Fcodeberg.org%2Fada&output=json&limit=1&fl=timestamp":
                [["timestamp"], ["20200105120000"]],
        })

    def test_domains_are_checked_only_when_ticked_as_yours(self) -> None:
        web = self.web()
        result = footprint.self_audit({"domains": ["ada.dev"], "authorized": False}, {}, web)
        self.assertEqual(result.domains, [])
        self.assertFalse(any("ada.dev" in url for url in web.asked))

    def test_the_audit_gives_a_graph_a_timeline_and_a_fix_list(self) -> None:
        result = footprint.self_audit({"usernames": ["ada"], "domains": ["ada.dev"], "authorized": True},
                                      {"Codeberg": SITES["Codeberg"]}, self.web())
        domain = result.domains[0]
        self.assertEqual((domain["subdomains"], domain["spf"], domain["dmarc"]), (["www.ada.dev"], True, False))
        self.assertEqual(domain["hosts"][0]["blocklists"],
                         {"zen.spamhaus.org": "unchecked", "bl.spamcop.net": "listed", "b.barracudacentral.org": "clear"})
        data = result.as_dict()
        fixes = [item["fix"] for item in footprint.checklist(result, today=date(2026, 12, 20))]
        self.assertEqual(fixes[:3], ["Close Remote Desktop (port 3389) on 203.0.113.7", "Patch 203.0.113.7", "Renew ada.dev"])
        self.assertIn("Add a DMARC record to ada.dev", fixes)
        self.assertEqual([event["date"] for event in data["timeline"]][:3], ["2019-02-01", "2019-03-01", "2020-01-05"])
        self.assertIn({"from": "handle:ada", "to": "account:https://codeberg.org/ada"}, data["graph"]["links"])
        self.assertIn("Fix first:", footprint.report(result))


class FakeApp(FootprintActions):
    def __init__(self, advance: bool, authorized: bool = False) -> None:
        self.settings: dict[str, Any] = {"advance": advance}
        self.folder = Path(tempfile.mkdtemp())
        self.authorized = authorized
        self.filed: list[tuple[str, str]] = []

    def _data_folder(self) -> Path:
        return self.folder

    def _save_setting(self, key: str, value: Any) -> None:
        self.settings[key] = value

    def _update(self, **_changes: Any) -> None:
        pass

    def _bughunter_root(self) -> Path:
        root = self.folder / "bughunter"
        root.mkdir(exist_ok=True)
        if self.authorized:
            (root / ".nova-bughunter.json").write_text(json.dumps({"skills": [], "authorized": True}), encoding="utf-8")
        return root

    def _skills_home(self) -> Path:
        return self.folder / "skills"

    def _filer(self, _topic: str):  # type: ignore[no-untyped-def]
        return lambda title, note: self.filed.append((title, note))


class GateTests(unittest.TestCase):
    def test_footprint_needs_max_mode_then_the_consent(self) -> None:
        self.assertIn("Max mode", FakeApp(advance=False)._act_footprint_self({})["error"])
        app = FakeApp(advance=True)
        app._act_footprint_ids({"usernames": "ada\nada", "domains": "ada.dev", "authorized": True})
        self.assertEqual(app._footprint_ids()["usernames"], ["ada"])
        asked = app._act_footprint_person({"text": "ada_l", "purpose": footprint.PURPOSES[0]})
        self.assertIn("never finds home addresses", asked["text"])
        self.assertIsNone(app._footprint_gate({"confirmed": True}))
        self.assertIsNone(FakeApp(advance=True, authorized=True)._footprint_gate({}), "the BugHunter consent counts")

    def test_a_case_is_kept_on_this_pc_and_filed_in_the_library(self) -> None:
        app = FakeApp(advance=True, authorized=True)
        case = app._footprint_save(footprint.Result("person", "ada_l", purpose=footprint.PURPOSES[0], when="now"))
        self.assertEqual(app._footprint_cases()[0]["purpose"], footprint.PURPOSES[0])
        self.assertEqual(app._act_footprint_case({"id": case["id"]})["case"]["subject"], "ada_l")
        self.assertIn("Purpose:", app.filed[0][1])
        self.assertEqual(app._act_footprint_delete({"id": "../../x"})["cases"][0]["id"], case["id"], "only case files")

    def test_no_brain_or_roommaster_can_start_a_search(self) -> None:
        import roommasters
        import tool_registry
        names = json.dumps([getattr(tool, "name", str(tool)) for tool in getattr(tool_registry, "TOOLS", [])])
        self.assertNotIn("footprint", names.lower())
        self.assertNotIn("footprint", json.dumps([room.tools for room in __import__("rooms").ROOMS.values()]))
        self.assertTrue(hasattr(roommasters, "Notebook"))


if __name__ == "__main__":
    unittest.main()

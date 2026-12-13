"""No network calls: test exact HTTPS request contract and raw evidence failures."""
import base64
import copy
import json
import unittest
from unittest.mock import patch, Mock

from scripts import ops06b_github_transport_candidate as candidate
from scripts.worker_release_governance import Hold

HEAD = "a" * 40
TOKEN = "fixture_token_not_a_real_secret"
TARGET = candidate.Target("lab-owner", "lab-anchor", 123)
P = TARGET.path
REF = {"ref": "refs/heads/anchor", "object": {"type": "commit", "sha": HEAD}}


def fixture():
    return {
        P: {"id": 123, "full_name": TARGET.full_name, "private": True,
            "archived": False, "disabled": False},
        "/installation/repositories?per_page=100": {
            "total_count": 1, "repositories": [{"id": 123, "full_name": TARGET.full_name}]},
        P + "/branches/anchor": {"name": "anchor", "protected": True, "commit": {"sha": HEAD}},
        P + "/git/ref/heads/anchor": copy.deepcopy(REF),
        P + "/rulesets?includes_parents=true&per_page=100": [{"id": 456}],
        P + "/rulesets/456?includes_parents=true": {"id": 456, "bypass_actors": [],
                                                "rules": [{"type": "deletion"}]},
        P + "/rules/branches/anchor?per_page=100": [{"type": "deletion"}],
        P + "/branches/anchor/protection": None,
    }


class TransportCandidateTests(unittest.TestCase):
    def setUp(self):
        self.reader = candidate.Reader(TARGET, TOKEN)

    def test_exact_pinned_https_read_and_closed_connection(self):
        response = Mock(status=200)
        response.getheader.side_effect = lambda name: {"Content-Type": "application/json"}.get(name)
        response.read.return_value = b'{"ok":true}'
        with patch.object(candidate.http.client, "HTTPSConnection") as factory:
            connection = factory.return_value
            connection.getresponse.return_value = response
            self.assertEqual(self.reader.get(P), {"ok": True})
            self.assertEqual(factory.call_args.args, ("api.github.com",))
            self.assertTrue(factory.call_args.kwargs["context"].check_hostname)
            self.assertEqual(factory.call_args.kwargs["timeout"], 5)
            self.assertEqual(connection.request.call_args.args, ("GET", P))
            self.assertEqual(connection.request.call_args.kwargs["headers"]["Authorization"], "Bearer " + TOKEN)
            connection.close.assert_called_once()

    def test_invalid_http_response_and_no_retry(self):
        for status, link, content_type, body in (
            (302, None, "application/json", b"{}"),
            (403, None, "application/json", b"{}"),
            (429, None, "application/json", b"{}"),
            (200, "<next>", "application/json", b"{}"),
            (200, None, "text/html", b"{}"),
            (200, None, "application/json", b'{"id":1,"id":2}'),
            (200, None, "application/json", b'{"n":NaN}'),
            (200, None, "application/json", b"x" * (candidate.MAX_BODY + 1)),
        ):
            with self.subTest(status=status, link=link, content_type=content_type):
                response = Mock(status=status)
                response.getheader.side_effect = lambda name: {"Link": link, "Content-Type": content_type}.get(name)
                response.read.return_value = body
                with patch.object(candidate.http.client, "HTTPSConnection") as factory:
                    connection = factory.return_value
                    connection.getresponse.return_value = response
                    with self.assertRaises(Hold):
                        self.reader.get(P)
                    connection.request.assert_called_once()
                    connection.close.assert_called_once()

    def test_transport_timeout_redacts_token(self):
        with patch.object(candidate.http.client, "HTTPSConnection") as factory:
            connection = factory.return_value
            connection.request.side_effect = TimeoutError(TOKEN)
            with self.assertRaisesRegex(Hold, "^ANCHOR_OBSERVER_UNAVAILABLE$"):
                self.reader.get(P)
            connection.request.assert_called_once()
            connection.close.assert_called_once()

    def test_arbitrary_path_and_missing_not_allowed(self):
        with patch.object(candidate.http.client, "HTTPSConnection") as factory:
            for path in ("/graphql", "https://attacker.invalid/", P + "/issues", P + "/branches/main"):
                with self.assertRaisesRegex(Hold, "ENDPOINT_DENIED"):
                    self.reader.get(path)
            with self.assertRaisesRegex(Hold, "MISSING_NOT_ALLOWED"):
                self.reader.get(P, allow_missing=True)
            factory.assert_not_called()

    def test_classic_404_only_observation(self):
        response = Mock(status=404)
        with patch.object(candidate.http.client, "HTTPSConnection") as factory:
            factory.return_value.getresponse.return_value = response
            self.assertIsNone(self.reader.get(P + "/branches/anchor/protection", allow_missing=True))
            with self.assertRaisesRegex(Hold, "HTTP_REFUSED"):
                self.reader.get(P)

    def observe(self, data):
        with patch.object(self.reader, "get", side_effect=lambda path, **_: data[path]):
            return self.reader.observe()

    def test_observation_never_authorizes(self):
        value = self.observe(fixture())
        self.assertEqual(value["classification"], "OBSERVATION_ONLY_NOT_AUTHORIZATION")
        self.assertIsNone(value["classic_protection"])
        self.assertEqual(value["head"], HEAD)
        self.assertNotIn(TOKEN, repr(value))

    def test_repo_identity_and_private_scope_drift(self):
        for field, value in (("id", True), ("id", 321), ("private", False), ("archived", True)):
            data = fixture()
            data[P][field] = value
            with self.assertRaisesRegex(Hold, "REPOSITORY_DRIFT"):
                self.observe(data)

    def test_installation_extra_repo_refused(self):
        data = fixture()
        data["/installation/repositories?per_page=100"]["total_count"] = 2
        with self.assertRaisesRegex(Hold, "INSTALLATION_SCOPE"):
            self.observe(data)

    def test_branch_head_drift(self):
        data = fixture()
        data[P + "/git/ref/heads/anchor"]["object"]["sha"] = "b" * 40
        with self.assertRaisesRegex(Hold, "REF_DRIFT"):
            self.observe(data)

    def test_ref_drift_during_observation(self):
        data = fixture()
        refpath = P + "/git/ref/heads/anchor"
        reads = 0

        def get(path, **_):
            nonlocal reads
            if path == refpath:
                reads += 1
                if reads > 1:
                    return {"ref": REF["ref"], "object": {"type": "commit", "sha": "b"*40}}
            return data[path]

        with patch.object(self.reader, "get", side_effect=get):
            with self.assertRaisesRegex(Hold, "REF_DRIFT"):
                self.reader.observe()

    def test_rulesets_incomplete_or_duplicate(self):
        for listing in ([], [{"id": 456}, {"id": 456}], [{"id": True}]):
            data = fixture()
            data[P + "/rulesets?includes_parents=true&per_page=100"] = listing
            with self.assertRaises(Hold):
                self.observe(data)

    def test_hidden_bypass_actors_refused(self):
        data = fixture()
        del data[P + "/rulesets/456?includes_parents=true"]["bypass_actors"]
        with self.assertRaisesRegex(Hold, "RULESET_VISIBILITY"):
            self.observe(data)

    def test_empty_effective_rules_refused(self):
        data = fixture()
        data[P + "/rules/branches/anchor?per_page=100"] = []
        with self.assertRaisesRegex(Hold, "EFFECTIVE_RULES_INCOMPLETE"):
            self.observe(data)

    def test_application_repository_and_malformed_target_refused(self):
        for owner, repo, rid in (("13640226", "VORNEQ", 123), ("bad/owner", "anchor", 123),
                                 ("owner", "anchor", True)):
            with self.assertRaises(Hold):
                candidate.Target(owner, repo, rid)

    def test_cas_payload_exact_scope_no_mutation(self):
        body, sig = b'{"fixture":true}', b"s"*64
        with patch.object(candidate.http.client, "HTTPSConnection") as factory:
            value = candidate.cas_payload(TARGET, HEAD, body, sig)
            self.assertEqual(value["branch"], {"repositoryNameWithOwner": TARGET.full_name, "branchName": "anchor"})
            self.assertEqual(value["expectedHeadOid"], HEAD)
            additions = value["fileChanges"]["additions"]
            self.assertEqual([x["path"] for x in additions], ["checkpoint.json", "checkpoint.sig"])
            self.assertEqual([base64.b64decode(x["contents"]) for x in additions], [body, sig])
            factory.assert_not_called()

    def test_invalid_cas_payload_refused(self):
        for head, body, sig in (("main", b"x", b"s"*64), (HEAD, b"", b"s"*64),
                                (HEAD, b"x"*4097, b"s"*64), (HEAD, b"x", b"s")):
            with self.assertRaises(Hold):
                candidate.cas_payload(TARGET, head, body, sig)

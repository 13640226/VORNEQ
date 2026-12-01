"""Read-only GitHub evidence collector and CAS payload candidate.

No write transport, token minting, live grant consumption, DDL or CLI.
Observations are NOT authorization or proof of effective writer confinement.
"""
from dataclasses import dataclass
import base64
import http.client
import json
import re
import ssl
from urllib.parse import quote

from scripts.worker_release_governance import Hold

HOST = "api.github.com"
MAX_BODY = 2 * 1024 * 1024
API_VERSION = "2022-11-28"
SHA = re.compile(r"[0-9a-f]{40}")
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}")
BRANCH = "anchor"


def require(ok, code):
    if not ok:
        raise Hold(code)


def oid(value):
    require(type(value) is str and SHA.fullmatch(value), "ANCHOR_OID_INVALID")
    return value


def positive(value):
    return type(value) is int and value > 0


def unique_pairs(items):
    result = {}
    for key, value in items:
        require(key not in result, "ANCHOR_DUPLICATE_JSON_KEY")
        result[key] = value
    return result


@dataclass(frozen=True)
class Target:
    owner: str
    repo: str
    repo_id: int

    def __post_init__(self):
        require(type(self.owner) is str and NAME.fullmatch(self.owner)
                and type(self.repo) is str and NAME.fullmatch(self.repo)
                and positive(self.repo_id), "ANCHOR_TARGET_INVALID")
        # Never use the application repository or its main branch.
        require(self.repo.lower() != "vorneq", "APPLICATION_REPOSITORY_FORBIDDEN")

    @property
    def full_name(self):
        return self.owner + "/" + self.repo

    @property
    def path(self):
        return "/repos/" + quote(self.owner, safe="") + "/" + quote(self.repo, safe="")


class Reader:
    def __init__(self, target, token):
        require(type(target) is Target, "ANCHOR_TARGET_INVALID")
        require(type(token) is str and 20 <= len(token) <= 1024
                and re.fullmatch(r"[A-Za-z0-9_]+", token), "ANCHOR_TOKEN_INVALID")
        self.target = target
        self._token = token  # injected only; never read env, log, or persist

    def _allowed(self, path):
        p = self.target.path
        return path in (
            "/installation/repositories?per_page=100",
            p, p + "/branches/" + BRANCH,
            p + "/git/ref/heads/" + BRANCH,
            p + "/rulesets?includes_parents=true&per_page=100",
            p + "/rules/branches/" + BRANCH + "?per_page=100",
            p + "/branches/" + BRANCH + "/protection",
        ) or bool(re.fullmatch(re.escape(p) + r"/rulesets/[1-9][0-9]*\?includes_parents=true", path))

    def get(self, path, *, allow_missing=False):
        require(type(path) is str and self._allowed(path), "ANCHOR_ENDPOINT_DENIED")
        require(not allow_missing or path == self.target.path + "/branches/anchor/protection",
                "ANCHOR_MISSING_NOT_ALLOWED")
        conn = None
        try:
            # No redirects or proxy URL handling; fixed HTTPS hostname and TLS verification.
            conn = http.client.HTTPSConnection(HOST, timeout=5,
                                              context=ssl.create_default_context())
            conn.request("GET", path, headers={
                "Authorization": "Bearer " + self._token,
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": API_VERSION,
                "User-Agent": "VORNEQ-anchor-readonly-candidate",
            })
            resp = conn.getresponse()
            if allow_missing and resp.status == 404:
                return None  # absence is ambiguous, not proof of no classic protection
            require(resp.status == 200, "ANCHOR_HTTP_REFUSED")
            # Refuse pagination until a bounded, authenticated complete traversal exists.
            require(not resp.getheader("Link"), "ANCHOR_PAGINATION_UNVERIFIED")
            require((resp.getheader("Content-Type") or "").split(";")[0].strip()
                    == "application/json", "ANCHOR_CONTENT_TYPE")
            data = resp.read(MAX_BODY + 1)
            require(len(data) <= MAX_BODY, "ANCHOR_RESPONSE_TOO_LARGE")
            return json.loads(data, object_pairs_hook=unique_pairs,
                              parse_constant=lambda _: require(False, "ANCHOR_JSON_CONSTANT"))
        except Hold:
            raise
        except Exception:
            raise Hold("ANCHOR_OBSERVER_UNAVAILABLE") from None
        finally:
            if conn is not None:
                conn.close()

    def observe(self):
        """Read-only evidence, deliberately never returns an authorization decision."""
        p = self.target.path
        repo = self.get(p)
        require(type(repo) is dict and repo.get("id") == self.target.repo_id
                and type(repo.get("id")) is int
                and repo.get("full_name") == self.target.full_name
                and repo.get("private") is True
                and repo.get("archived") is False
                and repo.get("disabled") is False, "ANCHOR_REPOSITORY_DRIFT")
        installed = self.get("/installation/repositories?per_page=100")
        require(type(installed) is dict and type(installed.get("total_count")) is int
                and installed["total_count"] == 1
                and type(installed.get("repositories")) is list
                and len(installed["repositories"]) == 1, "ANCHOR_INSTALLATION_SCOPE")
        entry = installed["repositories"][0]
        require(type(entry) is dict and type(entry.get("id")) is int
                and entry["id"] == self.target.repo_id
                and entry.get("full_name") == self.target.full_name, "ANCHOR_INSTALLATION_SCOPE")
        branch = self.get(p + "/branches/anchor")
        ref = self.get(p + "/git/ref/heads/anchor")
        try:
            head = oid(branch["commit"]["sha"])
            require(branch["name"] == BRANCH and branch["protected"] is True
                    and ref["ref"] == "refs/heads/anchor" and ref["object"]["type"] == "commit"
                    and oid(ref["object"]["sha"]) == head, "ANCHOR_REF_DRIFT")
        except (KeyError, TypeError):
            raise Hold("ANCHOR_REF_INVALID") from None
        listing = self.get(p + "/rulesets?includes_parents=true&per_page=100")
        require(type(listing) is list and 1 <= len(listing) < 100, "ANCHOR_RULESETS_INCOMPLETE")
        ids = set()
        details = []
        for summary in listing:
            require(type(summary) is dict and positive(summary.get("id"))
                    and summary["id"] not in ids, "ANCHOR_RULESET_ID")
            rid = summary["id"]
            ids.add(rid)
            detail = self.get(p + f"/rulesets/{rid}?includes_parents=true")
            require(type(detail) is dict and type(detail.get("id")) is int
                    and detail["id"] == rid and type(detail.get("bypass_actors")) is list
                    and type(detail.get("rules")) is list, "ANCHOR_RULESET_VISIBILITY")
            details.append(detail)
        effective = self.get(p + "/rules/branches/anchor?per_page=100")
        require(type(effective) is list and 1 <= len(effective) < 100
                and all(type(r) is dict and type(r.get("type")) is str for r in effective),
                "ANCHOR_EFFECTIVE_RULES_INCOMPLETE")
        classic = self.get(p + "/branches/anchor/protection", allow_missing=True)
        require(classic is None or type(classic) is dict, "ANCHOR_CLASSIC_PROTECTION_INVALID")
        # Detect changes while collecting. Not a transaction or attestation.
        require(self.get(p + "/git/ref/heads/anchor") == ref, "ANCHOR_REF_DRIFT")
        return {"head": head, "repository_id": self.target.repo_id, "rulesets": details,
                "effective_rules": effective, "classic_protection": classic,
                "classification": "OBSERVATION_ONLY_NOT_AUTHORIZATION"}


def cas_payload(target, expected, body, signature):
    """Build a bounded GraphQL input; no mutation transport exists."""
    require(type(target) is Target, "ANCHOR_TARGET_INVALID")
    expected = oid(expected)
    require(type(body) is bytes and 1 <= len(body) <= 4096
            and type(signature) is bytes and len(signature) == 64, "ANCHOR_PAYLOAD_INVALID")
    return {"branch": {"repositoryNameWithOwner": target.full_name, "branchName": BRANCH},
            "expectedHeadOid": expected,
            "message": {"headline": "Signed migration checkpoint"},
            "fileChanges": {"additions": [
                {"path": "checkpoint.json", "contents": base64.b64encode(body).decode("ascii")},
                {"path": "checkpoint.sig", "contents": base64.b64encode(signature).decode("ascii")},
            ]}}

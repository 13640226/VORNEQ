"""Pure, offline identity evidence validation. No keys, tokens, network or runner.

All inputs are untrusted observations. A passing fixture is not authentication
or an operational authorization. No real repository/App IDs are embedded.
"""
from dataclasses import dataclass
import json

from scripts.ops06b_github_transport_candidate import unique_pairs
from scripts.worker_release_governance import Hold

MAX_BODY = 2 * 1024 * 1024
ROLE_PERMISSIONS = {
    "writer": {"contents": "write", "metadata": "read"},
    "observer": {"administration": "read", "contents": "read", "metadata": "read"},
}
IMMUTABLE_RULES = {"deletion", "non_fast_forward", "required_linear_history", "required_signatures"}
HOLD_RULES = {"creation", "update"}


def require(ok, code):
    if not ok:
        raise Hold(code)


def positive(value):
    return type(value) is int and value > 0


def parse_observation(raw):
    require(type(raw) is bytes and 0 < len(raw) <= MAX_BODY, "EVIDENCE_SIZE")
    try:
        return json.loads(raw, object_pairs_hook=unique_pairs,
                          parse_constant=lambda _: require(False, "EVIDENCE_NONFINITE"))
    except (ValueError, UnicodeError, RecursionError):
        raise Hold("EVIDENCE_JSON_INVALID") from None


@dataclass(frozen=True)
class Pins:
    role: str
    app_id: int
    installation_id: int
    owner_id: int
    repository_id: int
    slug: str
    repository: str

    def __post_init__(self):
        # Deliberately only synthetic identifiers in this lab.
        require(self.role in ROLE_PERMISSIONS and
                all(positive(x) for x in (self.app_id, self.installation_id,
                                         self.owner_id, self.repository_id)) and
                self.slug == "lab-anchor-" + self.role and
                self.repository == "lab-owner/lab-anchor", "FIXTURE_PINS_INVALID")


def verify_pair(writer, observer):
    require(type(writer) is Pins and type(observer) is Pins and
            writer.role == "writer" and observer.role == "observer" and
            writer.app_id != observer.app_id and
            writer.installation_id != observer.installation_id and
            (writer.owner_id, writer.repository_id, writer.repository) ==
            (observer.owner_id, observer.repository_id, observer.repository),
            "IDENTITY_SEPARATION_INVALID")


def obj(value):
    require(type(value) is dict, "EVIDENCE_OBJECT_REQUIRED")
    return value


def exact_id(value, expected):
    return positive(value) and value == expected


def validate_identity(pins, app, installations, repo_installation, repository):
    require(type(pins) is Pins, "FIXTURE_PINS_INVALID")
    app, repo_installation, repository = map(obj, (app, repo_installation, repository))
    perms = ROLE_PERMISSIONS[pins.role]
    require(exact_id(app.get("id"), pins.app_id) and app.get("slug") == pins.slug and
            exact_id(obj(app.get("owner")).get("id"), pins.owner_id) and
            app.get("permissions") == perms and app.get("events") == [],
            "APP_IDENTITY_PERMISSION_DRIFT")
    # A missing/null visibility field is UNKNOWN, not False.
    visibility = app.get("public")
    require(visibility is None or visibility is False, "APP_VISIBILITY_REFUSED")
    require(type(installations) is list and len(installations) == 1,
            "INSTALLATION_COUNT_INVALID")
    i = obj(installations[0])
    for entry in (i, repo_installation):
        require(exact_id(entry.get("id"), pins.installation_id) and
                exact_id(entry.get("app_id"), pins.app_id) and
                exact_id(obj(entry.get("account")).get("id"), pins.owner_id) and
                entry.get("repository_selection") == "selected" and
                entry.get("permissions") == perms and
                "suspended_at" in entry and entry["suspended_at"] is None,
                "INSTALLATION_SCOPE_DRIFT")
    require(exact_id(repository.get("id"), pins.repository_id) and
            repository.get("full_name") == pins.repository and
            repository.get("private") is True and repository.get("archived") is False,
            "REPOSITORY_IDENTITY_DRIFT")
    return {"role": pins.role, "app_visibility": "PRIVATE" if visibility is False else "UNKNOWN",
            "identity": "FIXTURE_MATCH",
            "installation_repository_count": "UNVERIFIED",
            "token_scope": "UNVERIFIED", "authorization": "HOLD"}


def validate_acl_observation(evidence):
    """Validate synthetic evidence fields, not filesystem state or key contents."""
    e = obj(evidence)
    require(set(e) == {"owner_matches", "inheritance_disabled", "extra_aces",
                       "allowed_principals", "reparse", "parent_protected"} and
            e["owner_matches"] is True and e["inheritance_disabled"] is True and
            type(e["extra_aces"]) is int and e["extra_aces"] == 0 and
            type(e["allowed_principals"]) is list and
            sorted(e["allowed_principals"], key=str) == ["SYSTEM", "fixture-owner"] and
            e["reparse"] is False and e["parent_protected"] is True,
            "KEY_ACL_EVIDENCE_REFUSED")
    return "FIXTURE_ACL_MATCH"


def validate_provisioning_rules(details, effective, immutable_id, hold_id):
    require(positive(immutable_id) and positive(hold_id) and immutable_id != hold_id,
            "RULESET_PINS_INVALID")
    expected = {immutable_id: IMMUTABLE_RULES, hold_id: HOLD_RULES}
    require(type(details) is list and len(details) == 2, "RULESET_COUNT")
    seen = set()
    for raw in details:
        d = obj(raw)
        rid = d.get("id")
        require(positive(rid) and rid in expected and rid not in seen and
                d.get("target") == "branch" and d.get("enforcement") == "active" and
                d.get("bypass_actors") == [] and
                d.get("conditions") == {"ref_name": {"include": ["refs/heads/anchor"], "exclude": []}},
                "RULESET_POLICY_DRIFT")
        rules = d.get("rules")
        require(type(rules) is list and all(type(r) is dict and set(r) == {"type"} and
                                           type(r["type"]) is str for r in rules),
                "RULESET_RULE_SHAPE")
        require(len(rules) == len(expected[rid]) and {r["type"] for r in rules} == expected[rid],
                "RULESET_RULE_DRIFT")
        seen.add(rid)
    require(type(effective) is list and len(effective) == 6, "EFFECTIVE_RULE_COUNT")
    pairs = []
    for raw in effective:
        r = obj(raw)
        rid, kind = r.get("ruleset_id"), r.get("type")
        require(positive(rid) and rid in expected and type(kind) is str and
                kind in expected[rid] and r.get("ruleset_source_type") == "Repository" and
                r.get("ruleset_source") == "lab-owner/lab-anchor",
                "EFFECTIVE_RULE_DRIFT")
        pairs.append((rid, kind))
    require(set(pairs) == {(rid, kind) for rid, kinds in expected.items() for kind in kinds},
            "EFFECTIVE_RULE_DRIFT")
    return "FIXTURE_PROVISIONING_HOLD_MATCH"

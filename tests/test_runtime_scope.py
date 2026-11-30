"""Review IMPL-v0.2 M-02: Attribute Support comes from the response, Q_{v,b} (DESIGN §6.2)
limits each runtime tool to items its backend fully supports, and deploy failures are
reported apart from check failures."""

from abt.catalog import load_catalog
from abt.fixtures import load_fixtures
from abt.impact import compute_impacts
from abt.runners import record
from abt.runtime import attribute_support
from abt.runtime_checks import Ctx, run_check


class _Pager:
    def __init__(self, pages):
        self.pages = pages

    def paginate(self, **_kw):
        return iter(self.pages)


class Stub:
    """A client that answers with fixed responses; missing keys model an emulator that
    answers without the attribute."""

    def __init__(self, pages=None, **calls):
        self._pages, self._calls = pages or {}, calls

    def get_paginator(self, op):
        return _Pager(self._pages.get(op, [{}]))

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        resp = self._calls[name]
        return lambda **_kw: resp


def _ctx(**clients):
    return Ctx(lambda svc: clients[svc])


def _support(q, result):
    return attribute_support(load_catalog(), {("x", q): [o.__dict__ for o in result.observations]}, [q])[q]


def test_2_14_list_policies_without_the_attribute_is_unsupported():
    iam = Stub(pages={"list_users": [{"Users": []}], "list_groups": [{"Groups": []}],
                      "list_roles": [{"Roles": []}], "list_policies": [{"IsTruncated": False}]})
    res = run_check("2.14", _ctx(iam=iam))
    assert res.verdict == "error"
    assert "iam:ListPolicies(OnlyAttached)" in _support("2.14", res)["unsupported"]


def test_3_1_1_policy_answer_without_the_attribute_is_unsupported():
    s3 = Stub(list_buckets={"Buckets": [{"Name": "abt-b"}]}, get_bucket_policy={})
    res = run_check("3.1.1", _ctx(s3=s3))
    assert res.verdict == "error"
    assert _support("3.1.1", res)["unsupported"] == ["s3:GetBucketPolicy"]


def test_3_1_4_public_access_block_without_the_attribute_is_unsupported():
    s3 = Stub(list_buckets={"Buckets": [{"Name": "abt-b"}]}, get_public_access_block={})
    res = run_check("3.1.4", _ctx(s3=s3, s3control=Stub(get_public_access_block={}),
                                  sts=Stub(get_caller_identity={"Account": "123456789012"})))
    assert res.verdict == "error"
    assert "s3control:GetPublicAccessBlock" in _support("3.1.4", res)["unsupported"]


def test_q_v_b_keeps_only_fully_supported_items():
    from abt.runtime import verifiable_on_backend

    support = {"2.8": {"k": 2, "n": 2, "value": 1.0}, "2.14": {"k": 1, "n": 2, "value": 0.5},
               "3.3.1": {"k": 0, "n": 0, "value": None}}
    assert verifiable_on_backend(support, ["2.8", "2.14", "3.3.1"]) == {"2.8"}


def test_deploy_failures_are_scored_apart_from_check_failures():
    from abt.runtime import deployed_accuracy

    cat = load_catalog()
    fixtures = [f for f in load_fixtures() if f.id.startswith("efs/")]
    impacts = {k: v for k, v in compute_impacts(cat, load_fixtures()).items() if k.startswith("efs/")}
    tool = "ours-runtime@X"
    failed = "efs/m-enc-false"
    verdicts = []
    for f in fixtures:
        for q in cat.implemented_static():
            want = f.expected.get(q, "na")
            verdicts.append(record(f.id, q, tool, "error" if f.id == failed else want, backend="X"))
    deploy = {f.id: {"ok": f.id != failed} for f in fixtures}
    acc = deployed_accuracy(cat, fixtures, impacts, verdicts, tool, deploy, covered={"3.3.1"}, seed=1, resamples=200)
    assert acc["excluded_deploy_failed"] == [failed]
    item = acc["items"]["3.3.1"]
    assert failed not in item["missed"] and item["VDR"]["value"] == 1.0


ADMIN_DOC = {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Action": "*", "Resource": "*"}]}


def _two_pages(key, second):
    """Paginated answer (as AWS gives past MaxItems=100) whose first page is empty."""
    return [{key: [], "IsTruncated": True, "Marker": "m"}, {key: second, "IsTruncated": False}]


def test_2_13_reads_every_page_of_user_policies():
    """Review IMPL-v0.2 m-02: a direct call sees only the first page."""
    iam = Stub(pages={"list_users": [{"Users": [{"UserName": "u1"}]}],
                      "list_user_policies": _two_pages("PolicyNames", ["inline-1"]),
                      "list_attached_user_policies": [{"AttachedPolicies": []}]},
               list_user_policies={"PolicyNames": [], "IsTruncated": True, "Marker": "m"},
               list_attached_user_policies={"AttachedPolicies": [], "IsTruncated": False})
    assert run_check("2.13", _ctx(iam=iam)).verdict == "fail"


def test_2_14_reads_every_page_of_role_policies():
    iam = Stub(pages={"list_users": [{"Users": []}], "list_groups": [{"Groups": []}],
                      "list_roles": [{"Roles": [{"RoleName": "r1"}]}],
                      "list_role_policies": _two_pages("PolicyNames", ["admin"]),
                      "list_attached_role_policies": [{"AttachedPolicies": []}],
                      "list_policies": [{"Policies": []}]},
               list_role_policies={"PolicyNames": [], "IsTruncated": True, "Marker": "m"},
               list_attached_role_policies={"AttachedPolicies": [], "IsTruncated": False},
               get_role_policy={"PolicyDocument": ADMIN_DOC})
    assert run_check("2.14", _ctx(iam=iam)).verdict == "fail"

from abt.runners import aggregate_mapped, load_tool_map, parse_checkov


def test_parse_checkov_report_shape():
    report = {"results": {
        "passed_checks": [{"check_id": "CKV_AWS_16", "resource": "aws_db_instance.db"}],
        "failed_checks": [{"check_id": "CKV_AWS_17", "resource": "aws_db_instance.db"}],
    }}
    assert parse_checkov(report) == [("CKV_AWS_16", "aws_db_instance.db", "PASSED"),
                                     ("CKV_AWS_17", "aws_db_instance.db", "FAILED")]


def test_aggregation_rule():
    results = [("CKV_AWS_53", "b", "PASSED"), ("CKV_AWS_54", "b", "FAILED"), ("CKV_X", "c", "FAILED")]
    assert aggregate_mapped(results, ["CKV_AWS_53", "CKV_AWS_54"])[0] == "fail"
    assert aggregate_mapped(results, ["CKV_AWS_53"])[0] == "pass"
    assert aggregate_mapped(results, ["CKV_AWS_99"])[0] == "na"


def test_tool_map_covers_implemented_items():
    items = load_tool_map("checkov")["items"]
    assert set(items) == {"2.8", "2.9", "2.13", "2.14", "2.16", "3.1.1", "3.1.4",
                          "3.2.1", "3.2.2", "3.2.3", "3.3.1"}
    for entry in items.values():
        assert set(entry["narrow"]) <= set(entry["broad"])

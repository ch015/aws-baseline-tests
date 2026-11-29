import pytest

from abt.catalog import load_catalog

EXPECTED_IMPLEMENTED = ["2.8", "2.9", "2.13", "2.14", "2.16", "3.1.1", "3.1.4", "3.2.1", "3.2.2", "3.2.3", "3.3.1"]


@pytest.fixture(scope="module")
def catalog():
    return load_catalog()


def test_catalog_has_all_70_items(catalog):
    assert len(catalog.ids()) == 70
    assert catalog.ids()[0] == "2.1.1" and catalog.ids()[-1] == "6.8"


def test_implemented_items(catalog):
    assert catalog.implemented_static() == EXPECTED_IMPLEMENTED


def test_unclassified_items_have_no_summary(catalog):
    unclassified = [q for q in catalog.ids() if catalog[q]["review_status"] == "unclassified"]
    assert unclassified == ["2.1.2", "2.1.3", "2.1.4", "6.8"]
    assert all(catalog[q]["summary_ko"] is None for q in unclassified)


def test_implemented_items_have_static_class(catalog):
    for q in catalog.implemented_static():
        assert set(catalog[q]["class"]) & {"S-state", "S-decl"}, q


def test_time_dependent_items_are_not_static_only(catalog):
    for q in catalog.ids():
        if catalog[q]["time_dependent"]:
            assert not set(catalog[q]["class"]) & {"S-state", "E"}, q

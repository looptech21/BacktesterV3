from __future__ import annotations

from backtester.gui.pages.compare_page import resolve_group_filter_default


def test_resolve_group_filter_default_prefers_requested_group() -> None:
    options = {"all": "All Runs", "grp_1": "Sweep grp_1"}
    assert resolve_group_filter_default(options, "grp_1") == "grp_1"


def test_resolve_group_filter_default_falls_back_to_all() -> None:
    options = {"all": "All Runs", "grp_1": "Sweep grp_1"}
    assert resolve_group_filter_default(options, "missing") == "all"
    assert resolve_group_filter_default(options, None) == "all"

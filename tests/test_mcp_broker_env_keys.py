"""Regression tests for platform-independent child environment policy validation."""
import os
import sys

import pytest

from bioimagingmcp.mcp_broker import MCPBrokerConfig


def _config(child_env):
    return MCPBrokerConfig(
        command=(sys.executable,),
        allowed_executables=frozenset({os.path.realpath(sys.executable)}),
        allowed_tools=frozenset({"read"}),
        child_env=child_env,
    )


@pytest.mark.parametrize(
    "key",
    ["path", "pythonpath", "pythonhome", "ld_preload", "node_options", "bash_env"],
)
def test_config_rejects_case_variants_of_blocked_child_environment_keys(key):
    with pytest.raises(ValueError, match="cannot override"):
        _config(((key, "/unsafe"),))


def test_config_rejects_child_environment_names_that_only_differ_by_case():
    with pytest.raises(ValueError, match="duplicate names ignoring case"):
        _config((("BIOIMAGINGMCP_FIXTURE_TOKEN", "first"), ("bioimagingmcp_fixture_token", "second")))

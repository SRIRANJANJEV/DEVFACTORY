import pytest
from pydantic import ValidationError

from devfactory.models.contracts import AcceptanceCriterion, RepoSnapshot, RunConfig

GOOD = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"


def _snap(commit):
    return RepoSnapshot(repo_url="https://github.com/pallets/click", repo_id="pallets/click", release_tag="8.5.1",
                        base_commit=commit, license="BSD-3-Clause", language="python", framework="click",
                        test_runner="pytest", clean_tree_fingerprint="x", checkout_path=".")


def test_base_commit_must_be_full_hash():
    assert _snap(GOOD).base_commit == GOOD
    for bad in ("cf19179", GOOD.upper(), GOOD + "0", "main"):
        with pytest.raises(ValidationError):
            _snap(bad)


def test_criterion_id_format():
    AcceptanceCriterion(id="AC-1", text="x")
    with pytest.raises(ValidationError):
        AcceptanceCriterion(id="1", text="x")


def test_run_config_bounds():
    assert RunConfig().target == 5 and RunConfig().max_repairs == 2
    with pytest.raises(ValidationError):
        RunConfig(target=0)

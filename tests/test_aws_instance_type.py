"""Validate launch-size overrides without contacting AWS."""

import pytest

from harness import aws_spot


@pytest.mark.parametrize("market", ["spot", "on-demand"])
def test_worker_size_override_applies_to_every_launch(monkeypatch, market):
    monkeypatch.setenv("AWS_INSTANCE_TYPE", "t3.medium")
    monkeypatch.setattr(aws_spot._local, "kind", market, raising=False)
    for original in ("t3.xlarge", "t3.large"):
        params = {"InstanceType": original}
        aws_spot._on_run_instances(params)
        assert params["InstanceType"] == "t3.medium"
        assert ("InstanceMarketOptions" in params) == (market == "spot")


def test_unset_worker_size_preserves_upstream_default(monkeypatch):
    monkeypatch.delenv("AWS_INSTANCE_TYPE", raising=False)
    params = {"InstanceType": "t3.xlarge"}
    aws_spot._on_run_instances(params)
    assert params["InstanceType"] == "t3.xlarge"


def test_unsupported_worker_size_is_rejected(monkeypatch):
    monkeypatch.setenv("AWS_INSTANCE_TYPE", "p5.48xlarge")
    with pytest.raises(ValueError, match="AWS_INSTANCE_TYPE"):
        aws_spot._on_run_instances({"InstanceType": "t3.xlarge"})

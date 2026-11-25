"""Launch OSWorld's VMs as spot or on-demand without editing OSWorld.

OSWorld starts EC2 instances in two places: at allocation (providers/aws/manager.py) and on every task
reset (providers/aws/provider.py, revert_to_snapshot). Both use boto3.client("ec2") from boto3's default
session, so one botocore hook on that session sees every RunInstances call. Each worker thread says which
market it uses; the hook adds the spot request and run tags.
"""

from __future__ import annotations

import os
import threading

import boto3

_local = threading.local()
_installed = False
RUN_TAG = {"value": "unset"}


def set_market(kind: str) -> None:
    assert kind in ("spot", "on-demand"), kind
    _local.kind = kind


def _on_run_instances(params: dict, **_kwargs) -> None:
    # OSWorld's initial allocation hard-codes t3.xlarge; apply the override to
    # both allocation and reset without changing the pinned third-party code.
    instance_type = os.environ.get("AWS_INSTANCE_TYPE")
    if instance_type:
        if instance_type not in ("t3.medium", "t3.large", "t3.xlarge"):
            raise ValueError("AWS_INSTANCE_TYPE must be t3.medium, t3.large, or t3.xlarge")
        params["InstanceType"] = instance_type
    kind = getattr(_local, "kind", "on-demand")
    tags = [{"Key": "project", "Value": "osworld"}, {"Key": "run", "Value": RUN_TAG["value"]},
            {"Key": "market", "Value": kind}]
    owner = os.environ.get("OSWORLD_OWNER")
    if owner:
        tags.append({"Key": "owner", "Value": owner})
    specifications = params.setdefault("TagSpecifications", [])
    for resource in ("instance", "volume"):
        spec = next((s for s in specifications if s["ResourceType"] == resource), None)
        if spec is None:
            spec = {"ResourceType": resource, "Tags": []}
            specifications.append(spec)
        merged = {t["Key"]: t["Value"] for t in spec["Tags"]}
        merged.update({t["Key"]: t["Value"] for t in tags})
        spec["Tags"] = [{"Key": k, "Value": v} for k, v in merged.items()]
    if kind == "spot":
        params["InstanceMarketOptions"] = {"MarketType": "spot", "SpotOptions": {
            "SpotInstanceType": "one-time", "InstanceInterruptionBehavior": "terminate"}}


def install(run_name: str, profile: str | None = None, region: str = "us-east-1") -> None:
    global _installed
    RUN_TAG["value"] = run_name
    if not _installed:
        boto3.setup_default_session(profile_name=profile, region_name=region)
        boto3.DEFAULT_SESSION.events.register("provide-client-params.ec2.RunInstances", _on_run_instances)
        # boto3 sessions aren't thread-safe; clients are. OSWorld calls boto3.client() from every worker
        # thread, so serialize client creation on the shared default session.
        lock, make = threading.Lock(), boto3.DEFAULT_SESSION.client

        def client(*args, **kwargs):
            with lock:
                return make(*args, **kwargs)

        boto3.client = client
        _installed = True


def terminate_run(run_name: str, profile: str | None = None, region: str = "us-east-1") -> list[str]:
    """Backstop cleanup: terminate every instance tagged with this run."""
    ec2 = boto3.session.Session(profile_name=profile, region_name=region).client("ec2")
    ids = [i["InstanceId"] for r in ec2.describe_instances(Filters=[
        {"Name": "tag:run", "Values": [run_name]},
        {"Name": "instance-state-name", "Values": ["pending", "running", "stopping", "stopped"]}])["Reservations"]
           for i in r["Instances"]]
    if ids:
        ec2.terminate_instances(InstanceIds=ids)
    return ids

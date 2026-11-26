"""One-time AWS setup for the OSWorld runs (us-east-1, default VPC). Free: creates no instances.

Run once with an account admin's credentials (an admin IAM user or role, not the root user's keys):
    uv run --with boto3 python scripts/aws_setup.py            # show what it would do
    uv run --with boto3 python scripts/aws_setup.py --apply    # do it

Creates (each step skips what already exists):
  1. Security group osworld-vm: OSWorld's 8 inbound ports, open only inside the VPC (172.31.0.0/16).
     OSWorld's guide opens SSH and NoVNC to the world; the image's login is public, so we don't.
  2. Security group osworld-controller: SSH from this machine's current public IP only.
  3. IAM role osworld-scheduler-ec2-terminate: lets EventBridge Scheduler terminate instances.
     OSWorld schedules every VM to terminate after 180 min with it (backstop for stray VMs).
  4. Spot service-linked role (needed once per account before the first spot launch).
  5. Managed policy osworld-runner: what the runs need, and no more:
     - launch only t3.medium / t3.large / t3.xlarge, in us-east-1;
     - describe and terminate instances; create and delete osworld-ttl-* schedules;
     - pass only the two roles above/below; read service quotas; read Ubuntu AMI ids from SSM;
     - update the SSH rule of osworld-controller only (your home IP can change).
     No IAM write permissions, so leaked keys can't grant themselves more.
  6. IAM role + instance profile osworld-controller with that policy (the controller uses this,
     so no access keys are copied onto it).
  7. IAM user osworld-runner with that policy and an access key, saved to ~/.aws/credentials as
     profile [osworld]. After it works, delete the root access key in the AWS console.
  8. Key pair osworld-controller, private key saved to ~/.ssh/osworld-controller.pem.
Writes non-secret ids to aws/config.json.
"""

from __future__ import annotations

import argparse
import configparser
import json
import os
import urllib.request
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

REGION = "us-east-1"
VPC_CIDR = "172.31.0.0/16"
VM_PORTS = [22, 80, 5000, 5910, 8006, 8080, 8081, 9222]
INSTANCE_TYPES = ["t3.medium", "t3.large", "t3.xlarge"]
SCHED_ROLE = "osworld-scheduler-ec2-terminate"
CTRL_ROLE = "osworld-controller"
POLICY = "osworld-runner"
USER = "osworld-runner"
KEY = "osworld-controller"
ROOT = Path(__file__).resolve().parents[1]
CFG = ROOT / "aws" / "config.json"
PEM = Path.home() / ".ssh" / f"{KEY}.pem"


def runner_policy(account: str, ctrl_sg: str | None) -> dict:
    ec2 = f"arn:aws:ec2:{REGION}:{account}"
    extra = [{"Sid": "UpdateControllerSshIp", "Effect": "Allow",
              "Action": ["ec2:AuthorizeSecurityGroupIngress", "ec2:RevokeSecurityGroupIngress"],
              "Resource": f"{ec2}:security-group/{ctrl_sg}"}] if ctrl_sg else []
    return {"Version": "2012-10-17", "Statement": extra + [
        {"Sid": "LaunchSmallInstancesOnly", "Effect": "Allow", "Action": "ec2:RunInstances",
         "Resource": f"arn:aws:ec2:{REGION}:{account}:instance/*",
         "Condition": {"StringEquals": {"ec2:InstanceType": INSTANCE_TYPES}}},
        {"Sid": "LaunchSupportingResources", "Effect": "Allow", "Action": "ec2:RunInstances",
         "Resource": [f"{ec2}:{r}/*" for r in ("volume", "network-interface", "subnet", "security-group",
                                               "key-pair", "spot-instances-request")]
                     + [f"arn:aws:ec2:{REGION}::image/*", f"{ec2}:image/*"]},
        {"Sid": "ManageInstances", "Effect": "Allow",
         "Action": ["ec2:TerminateInstances", "ec2:CreateTags", "ec2:Describe*", "ec2:GetConsoleOutput"],
         "Resource": "*", "Condition": {"StringEquals": {"aws:RequestedRegion": REGION}}},
        {"Sid": "TtlSchedules", "Effect": "Allow",
         "Action": ["scheduler:CreateSchedule", "scheduler:DeleteSchedule", "scheduler:GetSchedule"],
         "Resource": f"arn:aws:scheduler:{REGION}:{account}:schedule/default/osworld-ttl-*"},
        {"Sid": "PassOnlyOurRoles", "Effect": "Allow", "Action": "iam:PassRole",
         "Resource": [f"arn:aws:iam::{account}:role/{SCHED_ROLE}", f"arn:aws:iam::{account}:role/{CTRL_ROLE}"]},
        {"Sid": "ReadOnly", "Effect": "Allow",
         "Action": ["servicequotas:GetServiceQuota", "servicequotas:ListServiceQuotas", "sts:GetCallerIdentity"],
         "Resource": "*"},
        {"Sid": "UbuntuAmiIds", "Effect": "Allow", "Action": ["ssm:GetParameter", "ssm:GetParameters"],
         "Resource": f"arn:aws:ssm:{REGION}::parameter/aws/service/canonical/*"},
    ]}


def step(apply: bool, what: str) -> bool:
    print(("DO   " if apply else "PLAN ") + what)
    return apply


def ensure_sg(ec2, vpc: str, name: str, desc: str, rules: list[tuple[int, str]], apply: bool) -> str | None:
    found = ec2.describe_security_groups(Filters=[{"Name": "group-name", "Values": [name]},
                                                  {"Name": "vpc-id", "Values": [vpc]}])["SecurityGroups"]
    if found:
        print(f"have security group {name} {found[0]['GroupId']}")
        return found[0]["GroupId"]
    if not step(apply, f"security group {name}: inbound {rules}"):
        return None
    sg = ec2.create_security_group(GroupName=name, Description=desc, VpcId=vpc)["GroupId"]
    ec2.authorize_security_group_ingress(GroupId=sg, IpPermissions=[
        {"IpProtocol": "tcp", "FromPort": p, "ToPort": p, "IpRanges": [{"CidrIp": c}]} for p, c in rules])
    ec2.create_tags(Resources=[sg], Tags=[{"Key": "project", "Value": "osworld"}])
    return sg


def ensure_role(iam, name: str, service: str, inline: dict | None, apply: bool) -> str:
    try:
        return iam.get_role(RoleName=name)["Role"]["Arn"]
    except ClientError:
        pass
    if not step(apply, f"IAM role {name} trusted by {service}"):
        return f"(would be) role/{name}"
    trust = {"Version": "2012-10-17", "Statement": [
        {"Effect": "Allow", "Principal": {"Service": service}, "Action": "sts:AssumeRole"}]}
    arn = iam.create_role(RoleName=name, AssumeRolePolicyDocument=json.dumps(trust),
                          Tags=[{"Key": "project", "Value": "osworld"}])["Role"]["Arn"]
    if inline:
        iam.put_role_policy(RoleName=name, PolicyName=f"{name}-inline", PolicyDocument=json.dumps(inline))
    return arn


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    s = boto3.session.Session(region_name=REGION)
    ec2, iam = s.client("ec2"), s.client("iam")
    account = s.client("sts").get_caller_identity()["Account"]

    vpc = ec2.describe_vpcs(Filters=[{"Name": "isDefault", "Values": ["true"]}])["Vpcs"][0]["VpcId"]
    subnets = {sn["AvailabilityZone"]: sn["SubnetId"] for sn in
               ec2.describe_subnets(Filters=[{"Name": "vpc-id", "Values": [vpc]}])["Subnets"]}
    offered = {o["Location"] for o in ec2.describe_instance_type_offerings(
        LocationType="availability-zone", Filters=[{"Name": "instance-type", "Values": ["t3.xlarge"]}])["InstanceTypeOfferings"]}
    subnets = {az: sn for az, sn in sorted(subnets.items()) if az in offered}
    my_ip = urllib.request.urlopen("https://checkip.amazonaws.com", timeout=10).read().decode().strip()

    vm_sg = ensure_sg(ec2, vpc, "osworld-vm", "OSWorld VMs: service ports inside the VPC only",
                      [(p, VPC_CIDR) for p in VM_PORTS], args.apply)
    ctrl_sg = ensure_sg(ec2, vpc, "osworld-controller", "OSWorld controller: SSH from the operator only",
                        [(22, f"{my_ip}/32")], args.apply)

    sched_arn = ensure_role(iam, SCHED_ROLE, "scheduler.amazonaws.com", {"Version": "2012-10-17", "Statement": [
        {"Effect": "Allow", "Action": "ec2:TerminateInstances", "Resource": "*"}]}, args.apply)

    try:
        iam.get_role(RoleName="AWSServiceRoleForEC2Spot")
        print("have spot service-linked role")
    except ClientError:
        if step(args.apply, "spot service-linked role"):
            iam.create_service_linked_role(AWSServiceName="spot.amazonaws.com")

    policy_arn = f"arn:aws:iam::{account}:policy/{POLICY}"
    try:
        iam.get_policy(PolicyArn=policy_arn)
        print(f"have policy {POLICY}")
    except ClientError:
        if step(args.apply, f"managed policy {POLICY}:\n{json.dumps(runner_policy(account, ctrl_sg), indent=1)}"):
            iam.create_policy(PolicyName=POLICY, PolicyDocument=json.dumps(runner_policy(account, ctrl_sg)),
                              Description="OSWorld runner: small EC2 instances, TTL schedules, pass own roles")

    ctrl_arn = ensure_role(iam, CTRL_ROLE, "ec2.amazonaws.com", None, args.apply)
    if args.apply:
        iam.attach_role_policy(RoleName=CTRL_ROLE, PolicyArn=policy_arn)
        try:
            iam.get_instance_profile(InstanceProfileName=CTRL_ROLE)
        except ClientError:
            step(True, f"instance profile {CTRL_ROLE}")
            iam.create_instance_profile(InstanceProfileName=CTRL_ROLE)
            iam.add_role_to_instance_profile(InstanceProfileName=CTRL_ROLE, RoleName=CTRL_ROLE)

    creds_path = Path.home() / ".aws" / "credentials"
    creds = configparser.ConfigParser()
    creds.read(creds_path)
    try:
        iam.get_user(UserName=USER)
        print(f"have IAM user {USER}")
    except ClientError:
        if step(args.apply, f"IAM user {USER} with policy {POLICY}; access key -> {creds_path} [osworld]"):
            iam.create_user(UserName=USER, Tags=[{"Key": "project", "Value": "osworld"}])
            iam.attach_user_policy(UserName=USER, PolicyArn=policy_arn)
    if args.apply and "osworld" not in creds:
        k = iam.create_access_key(UserName=USER)["AccessKey"]
        creds["osworld"] = {"aws_access_key_id": k["AccessKeyId"], "aws_secret_access_key": k["SecretAccessKey"]}
        with open(creds_path, "w") as f:
            creds.write(f)
        os.chmod(creds_path, 0o600)
        print(f"saved access key for {USER} as profile [osworld]")

    if not ec2.describe_key_pairs(Filters=[{"Name": "key-name", "Values": [KEY]}])["KeyPairs"]:
        if step(args.apply, f"key pair {KEY} -> {PEM}"):
            PEM.parent.mkdir(mode=0o700, exist_ok=True)
            material = ec2.create_key_pair(KeyName=KEY, KeyType="ed25519")["KeyMaterial"]
            # O_BINARY and newline="\n": on Windows, text mode would write CRLF, which ssh can't load
            fd = os.open(PEM, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600)
            with os.fdopen(fd, "w", newline="\n") as f:
                f.write(material)
    else:
        print(f"have key pair {KEY}")

    cfg = {"region": REGION, "vpc": vpc, "subnets_by_az": subnets, "vm_security_group": vm_sg,
           "controller_security_group": ctrl_sg, "scheduler_role_arn": sched_arn,
           "controller_instance_profile": CTRL_ROLE, "key_name": KEY, "key_path": str(PEM),
           "profile": "osworld", "operator_ip": my_ip}
    print(json.dumps(cfg, indent=1))
    if args.apply:
        CFG.parent.mkdir(exist_ok=True)
        CFG.write_text(json.dumps(cfg, indent=1) + "\n")
        print(f"wrote {CFG}")


if __name__ == "__main__":
    main()

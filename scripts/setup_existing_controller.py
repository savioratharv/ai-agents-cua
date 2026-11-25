"""Admin-only setup for Siddharth's existing controller. No instances are launched.

Run in AWS CloudShell with --apply after reviewing. Configuration output has no secrets.
Existing named resources must have our owner tag before they can be updated.
"""
import argparse
import json
import time
import boto3
from botocore.exceptions import ClientError

REGION = 'us-east-1'
OWNER = 'siddharth-checkpoint'
AMI = 'ami-0d23263edb96951d8'
ROLE = 'osworld-siddharth-controller'
TTL = 'osworld-siddharth-ttl'
TAGS = [{'Key': 'project', 'Value': 'osworld'}, {'Key': 'owner', 'Value': OWNER}]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true')
    ap.add_argument('--controller', required=True)
    ap.add_argument('--account', required=True)
    args = ap.parse_args()
    controller = args.controller
    session = boto3.Session(region_name=REGION)
    ec2, iam = session.client('ec2'), session.client('iam')
    account = session.client('sts').get_caller_identity()['Account']
    if account != args.account:
        raise RuntimeError('Wrong AWS account')
    inst = ec2.describe_instances(InstanceIds=[controller])['Reservations'][0]['Instances'][0]
    if inst.get('IamInstanceProfile'):
        expected = f'arn:aws:iam::{account}:instance-profile/{ROLE}'
        if inst['IamInstanceProfile']['Arn'] != expected:
            raise RuntimeError('Controller already has another profile; refusing replacement')
    subnet, vpc = inst['SubnetId'], inst['VpcId']
    if not args.apply:
        print(json.dumps({'controller': controller, 'subnet': subnet, 'roles': [ROLE, TTL],
                          'worker_ingress': inst['PrivateIpAddress'] + '/32', 'launches_instances': False}))
        return
    def owned(tags):
        if dict((t['Key'], t['Value']) for t in tags).get('owner') != OWNER:
            raise RuntimeError('Refusing to update resource without matching owner tag')
    def role(name, service, condition=None):
        statement = {'Effect': 'Allow', 'Principal': {'Service': service}, 'Action': 'sts:AssumeRole'}
        if condition:
            statement['Condition'] = condition
        trust = json.dumps({'Version': '2012-10-17', 'Statement': [statement]})
        try:
            existing = iam.get_role(RoleName=name)['Role']
            owned(existing.get('Tags', []))
            iam.update_assume_role_policy(RoleName=name, PolicyDocument=trust)
            return existing['Arn']
        except iam.exceptions.NoSuchEntityException:
            return iam.create_role(RoleName=name, AssumeRolePolicyDocument=trust, Tags=TAGS)['Role']['Arn']
    arn = f'arn:aws:ec2:{REGION}:{account}:'
    termination = {'Effect': 'Allow', 'Action': 'ec2:TerminateInstances', 'Resource': arn + 'instance/*',
                   'Condition': {'StringEquals': {'ec2:ResourceTag/project': 'osworld', 'ec2:ResourceTag/owner': OWNER}}}
    ttl_arn = role(TTL, 'scheduler.amazonaws.com', {'StringEquals': {'aws:SourceAccount': account},
        'ArnEquals': {'aws:SourceArn': f'arn:aws:scheduler:{REGION}:{account}:schedule-group/default'}})
    iam.put_role_policy(RoleName=TTL, PolicyName='terminate-owned-workers', PolicyDocument=json.dumps(
        {'Version': '2012-10-17', 'Statement': [termination]}))
    groups = ec2.describe_security_groups(Filters=[{'Name': 'vpc-id', 'Values': [vpc]},
        {'Name': 'group-name', 'Values': ['osworld-siddharth-workers']}])['SecurityGroups']
    if groups:
        owned(groups[0].get('Tags', []))
        sg = groups[0]['GroupId']
    else:
        sg = ec2.create_security_group(GroupName='osworld-siddharth-workers',
            Description='OSWorld workers reachable only from dedicated controller', VpcId=vpc,
            TagSpecifications=[{'ResourceType': 'security-group', 'Tags': TAGS}])['GroupId']
    for port in [22, 80, 5000, 5910, 8006, 8080, 8081, 9222]:
        try:
            ec2.authorize_security_group_ingress(GroupId=sg, IpPermissions=[{'IpProtocol': 'tcp',
                'FromPort': port, 'ToPort': port, 'IpRanges': [{'CidrIp': inst['PrivateIpAddress'] + '/32'}]}])
        except ClientError as e:
            if e.response['Error']['Code'] != 'InvalidPermission.Duplicate':
                raise
    controller_arn = role(ROLE, 'ec2.amazonaws.com')
    statements = [
        {'Effect': 'Allow', 'Action': 'ec2:Describe*', 'Resource': '*',
         'Condition': {'StringEquals': {'aws:RequestedRegion': REGION}}},
        {'Effect': 'Allow', 'Action': 'servicequotas:GetServiceQuota', 'Resource': '*'},
        {'Effect': 'Allow', 'Action': 'ec2:RunInstances', 'Resource': [arn + 'instance/*'],
         'Condition': {'StringEquals': {'ec2:InstanceType': ['t3.medium', 't3.large', 't3.xlarge'],
           'aws:RequestTag/project': 'osworld', 'aws:RequestTag/owner': OWNER}}},
        {'Effect': 'Allow', 'Action': 'ec2:RunInstances', 'Resource': [arn + 'volume/*'],
         'Condition': {'StringEquals': {'aws:RequestTag/project': 'osworld', 'aws:RequestTag/owner': OWNER}}},
        {'Effect': 'Allow', 'Action': 'ec2:RunInstances', 'Resource': [
            f'arn:aws:ec2:{REGION}::image/{AMI}', arn + 'subnet/' + subnet,
            arn + 'security-group/' + sg, arn + 'network-interface/*']},
        {'Effect': 'Allow', 'Action': 'ec2:CreateTags', 'Resource': [arn + 'instance/*', arn + 'volume/*'],
         'Condition': {'StringEquals': {'ec2:CreateAction': 'RunInstances'}}},
        termination,
        {'Effect': 'Allow', 'Action': ['scheduler:CreateSchedule', 'scheduler:GetSchedule', 'scheduler:DeleteSchedule'],
         'Resource': f'arn:aws:scheduler:{REGION}:{account}:schedule/default/osworld-ttl-*'},
        {'Effect': 'Allow', 'Action': 'iam:PassRole', 'Resource': ttl_arn,
         'Condition': {'StringEquals': {'iam:PassedToService': 'scheduler.amazonaws.com'}}}]
    iam.put_role_policy(RoleName=ROLE, PolicyName='restricted-osworld-workers',
                        PolicyDocument=json.dumps({'Version': '2012-10-17', 'Statement': statements}))
    try:
        profile = iam.get_instance_profile(InstanceProfileName=ROLE)['InstanceProfile']
        owned(profile.get('Tags', []))
        if any(r['RoleName'] != ROLE for r in profile['Roles']):
            raise RuntimeError('Unexpected role in profile')
    except iam.exceptions.NoSuchEntityException:
        profile = iam.create_instance_profile(InstanceProfileName=ROLE, Tags=TAGS)['InstanceProfile']
    if not profile['Roles']:
        iam.add_role_to_instance_profile(InstanceProfileName=ROLE, RoleName=ROLE)
    if not inst.get('IamInstanceProfile'):
        for attempt in range(12):
            try:
                ec2.associate_iam_instance_profile(InstanceId=controller, IamInstanceProfile={'Name': ROLE})
                break
            except ClientError as e:
                if e.response['Error']['Code'] != 'InvalidParameterValue' or attempt == 11:
                    raise
                time.sleep(5)
    config = {'region': REGION, 'vpc': vpc, 'subnets_by_az': {inst['Placement']['AvailabilityZone']: subnet},
        'vm_security_group': sg, 'controller_security_group': inst['SecurityGroups'][0]['GroupId'],
        'scheduler_role_arn': ttl_arn, 'controller_instance_profile': ROLE,
        'key_name': inst['KeyName'], 'key_path': '../memgui-aws.pem', 'profile': None,
        'owner': OWNER, 'controller_id': controller, 'availability_zone': inst['Placement']['AvailabilityZone']}
    print('OSWORLD_CONFIG=' + json.dumps(config, sort_keys=True))
    print('SETUP_COMPLETE_NO_INSTANCES_LAUNCHED')

if __name__ == '__main__':
    main()

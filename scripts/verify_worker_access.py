import boto3,json,copy
from botocore.exceptions import ClientError
cfg=json.load(open('aws/config.json'))
s=boto3.Session(region_name=cfg['region']);e=s.client('ec2')
print('IDENTITY',s.client('sts').get_caller_identity()['Arn'])
tags=[{'Key':'project','Value':'osworld'},{'Key':'owner','Value':cfg['owner']}]
p={'ImageId':'ami-0d23263edb96951d8','InstanceType':'t3.medium','MinCount':1,'MaxCount':1,'NetworkInterfaces':[{'DeviceIndex':0,'SubnetId':cfg['subnets_by_az'][cfg['availability_zone']],'AssociatePublicIpAddress':True,'Groups':[cfg['vm_security_group']]}],'TagSpecifications':[{'ResourceType':r,'Tags':tags} for r in ['instance','volume']],'DryRun':True}
for case in ['allowed','oversized','untagged','wrong_group']:
    q=copy.deepcopy(p)
    if case=='oversized':q['InstanceType']='p5.48xlarge'
    if case=='untagged':q.pop('TagSpecifications')
    if case=='wrong_group':q['NetworkInterfaces'][0]['Groups']=[cfg['controller_security_group']]
    try:e.run_instances(**q);raise AssertionError('DryRun returned unexpectedly')
    except ClientError as err:
        code=err.response['Error']['Code'];print('DRY_RUN',case,code)
        assert code==('DryRunOperation' if case=='allowed' else 'UnauthorizedOperation'),code
try:e.terminate_instances(InstanceIds=[cfg['controller_id']],DryRun=True)
except ClientError as err:
    code=err.response['Error']['Code'];print('PROTECT_CONTROLLER',code);assert code=='UnauthorizedOperation'
print('INGRESS',[(p['FromPort'],[r['CidrIp'] for r in p['IpRanges']]) for p in e.describe_security_groups(GroupIds=[cfg['vm_security_group']])['SecurityGroups'][0]['IpPermissions']])
print('QUOTA',s.client('service-quotas').get_service_quota(ServiceCode='ec2',QuotaCode='L-1216C47A')['Quota']['Value'])

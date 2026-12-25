"""Verify confidentiality allowlist with a synthetic secret, never printed."""
from security_reports import sanitize
secret='synthetic-not-a-real-credential'
raw={'ArtifactName':'fixture','Results':[{'Target':'tracked.txt','Secrets':[{'RuleID':'test','Severity':'HIGH','StartLine':1,'EndLine':1,'Match':secret,'Code':{'Lines':[{'Content':secret}]} }],'CauseMetadata':{'Code':secret}}]}
safe=sanitize(raw,'secret')
assert secret not in str(safe)
assert safe['Results'][0]['Secrets'][0]['RuleID']=='test'
print('PASS: secret values and snippets omitted, location/rule retained')

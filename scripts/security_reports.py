"""Allowlist Trivy fields; secret values and code snippets must never be persisted."""
def safe_result(result,mode):
 safe={'Target':result.get('Target'),'Class':result.get('Class'),'Type':result.get('Type')}
 keys={'vuln':['VulnerabilityID','PkgName','InstalledVersion','FixedVersion','Status','Severity','Title','PrimaryURL'], 'misconfig':['ID','AVDID','Title','Severity','Status','Resolution','PrimaryURL'], 'secret':['RuleID','Category','Severity','Title','StartLine','EndLine']}
 field={'vuln':'Vulnerabilities','misconfig':'Misconfigurations','secret':'Secrets'}[mode]
 safe[field]=[{k:v.get(k) for k in keys[mode] if k in v} for v in result.get(field,[])]
 return safe
def sanitize(data,mode):
 return {'SchemaVersion':data.get('SchemaVersion'),'ArtifactName':data.get('ArtifactName'),'ArtifactType':data.get('ArtifactType'),'Results':[safe_result(x,mode) for x in data.get('Results',[])]}

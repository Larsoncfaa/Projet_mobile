"""Build a new immutable release; retain old tags and private build logs."""
from foundation_lib import *

report = []
for component in ['ingest', 'clean', 'aggregate', 'train', 'dashboard', 'airflow']:
    image = 'localhost:5001/mobility-' + component + ':1.2.0'
    file = 'airflow/Dockerfile' if component == 'airflow' else 'docker/Dockerfile.' + component
    with (WORK / ('audit-build-' + component + '.log')).open('w') as log:
        result = subprocess.run(['docker', 'build', '--pull=false', '-f', file, '-t', image, '.'], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError('Build failed: ' + component + '; private log retained')
    docker('push', image, timeout=900)
    docker('pull', image, timeout=900)
    info = json.loads(docker('image', 'inspect', image).stdout)[0]
    docker('run', '--rm', '--network', 'none', '--entrypoint', 'python', image, '-m', 'pip', 'check')
    report.append(dict(component=component, image=image, size_bytes=info['Size'], id=info['Id'], digests=info['RepoDigests'], user=info['Config']['User']))
    save('docs/audit-release-images.json', report)
    print(component + ': built, pushed, pulled; pip check passed; bytes=' + str(info['Size']), flush=True)

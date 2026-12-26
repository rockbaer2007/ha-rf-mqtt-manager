"""Build local review ZIP and a guarded, program-only first-install helper."""

import base64
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import zipfile
import json

root = Path(__file__).resolve().parents[1]
version = json.loads((root / "custom_components/ugso_rf_manager/manifest.json").read_text())["version"]
out = root / "dist"
out.mkdir(exist_ok=True)
archive = BytesIO()
with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
    for path in sorted((root / "custom_components" / "ugso_rf_manager").rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            z.write(path, path.relative_to(root).as_posix())
raw = archive.getvalue()
digest = sha256(raw).hexdigest()
(out / f"ugso-rf-mqtt-manager-{version}.zip").write_bytes(raw)
script = '''"""Program-only first installation. Existing installation is never overwritten."""
import ast,base64,hashlib,io,json,os,shutil
from datetime import datetime
from pathlib import Path,PurePosixPath
import zipfile
raw=base64.b64decode("PAYLOAD")
assert hashlib.sha256(raw).hexdigest()=="DIGEST"
target=Path('/config/custom_components/ugso_rf_manager')
stage=Path('/config/ugso_backups/rf_manager')/('stage-VERSION-'+datetime.now().strftime('%Y%m%d-%H%M%S'))
if target.exists():
    assert not target.is_symlink()
    prior_version=json.loads((target/'manifest.json').read_text())['version']
    assert prior_version in ('0.1.0','0.1.1','0.1.2','0.1.3','0.1.4','0.1.5','0.1.6'), 'Unexpected installed version'
    backup=Path('/config/ugso_backups/rf_manager')/('before-VERSION-'+datetime.now().strftime('%Y%m%d-%H%M%S'))
    backup.parent.mkdir(parents=True,exist_ok=True)
    shutil.copytree(target,backup)
    print('RF_MANAGER_SOURCE_BACKUP='+str(backup))
assert not stage.exists(), 'Staging directory already exists'
with zipfile.ZipFile(io.BytesIO(raw)) as archive:
    files={}
    prefix='custom_components/ugso_rf_manager/'
    for info in archive.infolist():
        assert info.filename.startswith(prefix) and not info.is_dir()
        rel=PurePosixPath(info.filename[len(prefix):])
        assert not rel.is_absolute() and '..' not in rel.parts
        data=archive.read(info)
        if rel.suffix=='.py':ast.parse(data,filename=str(rel))
        if rel.suffix=='.json':json.loads(data)
        files[rel]=data
    stage.mkdir(parents=True)
    for rel,data in files.items():
        p=stage/str(rel);p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
    for rel,data in files.items():assert (stage/str(rel)).read_bytes()==data
    if target.exists():
        target.rename(backup.parent/('retired-'+prior_version+'-'+datetime.now().strftime('%Y%m%d-%H%M%S')))
    stage.rename(target)
print('RF_MANAGER_INSTALLED=VERSION')
print('RF_MANAGER_FILES='+str(len(files)))
print('RF_MANAGER_SHA256=DIGEST')
'''.replace("PAYLOAD",base64.b64encode(raw).decode()).replace("DIGEST",digest).replace("VERSION",version)
(out / "install_rf_manager.py").write_text(script, encoding="utf-8")
print(f"ZIP_SHA256={digest}")
print(f"ZIP_BYTES={len(raw)}")

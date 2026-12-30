"""Package portable files and verify the extracted copies."""
import argparse
import hashlib
import os
from pathlib import Path
import zipfile

ROOT=Path(__file__).resolve().parent

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def build(zip_path,check):
    skip={'work','scratch','source','tmp','teacher_checkout','__pycache__','.venv','live-report',
          'dev-smoke'}
    files=[]
    for directory,dirs,names in os.walk(ROOT):
        dirs[:]=[d for d in dirs if d not in skip and not d.startswith(('expert_','audit_','tmp'))]
        for name in names:
            p=Path(directory)/name
            if name not in ('SHA256SUMS.txt',) and p.suffix not in ('.tmp','.pyc') and name!='worker.log':
                files.append(p)
    manifest=ROOT/'SHA256SUMS.txt'
    files.sort()
    manifest.write_text(''.join(digest(p)+'  '+p.relative_to(ROOT).as_posix()+'\n' for p in files),encoding='utf-8')
    check.mkdir(parents=True,exist_ok=False)
    with zipfile.ZipFile(zip_path,'x',zipfile.ZIP_DEFLATED) as archive:
        for p in [*files,manifest]:
            archive.write(p,p.relative_to(ROOT))
    with zipfile.ZipFile(zip_path) as archive:
        if archive.testzip(): raise ValueError('Bad ZIP checksum')
        archive.extractall(check)
    for line in (check/manifest.name).read_text().splitlines():
        h,n=line.split('  ',1)
        if digest(check/n)!=h: raise ValueError(n)
    print(len(files),zip_path.stat().st_size,digest(zip_path),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--zip',type=Path,required=True)
    p.add_argument('--check',type=Path,required=True)
    a=p.parse_args()
    build(a.zip,a.check)

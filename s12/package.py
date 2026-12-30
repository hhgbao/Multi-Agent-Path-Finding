"""Package the immutable Step 11 payload and a verified Step 12 study."""
import argparse,hashlib,os,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
old=ROOT.parent/'C9A-Step11-Results-Windows.zip'
target=ROOT.parent/'C9A-Step12-Ablation-Windows.zip'
SOURCE_HASH='3e3be30ab3116b40afa4639e11bb54971a1cea0ae8ddeadc817861f6bca2d009'
CHECKSUM='SHA256SUMS-BUOC-12.txt'

def sha(data):
    return hashlib.sha256(data).hexdigest()

def verify(root):
    size=0
    for row in (root/CHECKSUM).read_text(encoding='utf8').splitlines():
        h,name=row.split('  ',1)
        path=root/name
        if not path.resolve().is_relative_to(root.resolve()) or sha(path.read_bytes())!=h:
            raise ValueError('Manifest mismatch: '+name)
        size+=1
    print('Verified',size,'entries',flush=True)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--verify',action='store_true')
    args=parser.parse_args()
    if args.verify:
        verify(ROOT)
        return
    if sha(old.read_bytes())!=SOURCE_HASH:raise ValueError('Original ZIP changed')
    with zipfile.ZipFile(old) as archive:
        files={n:archive.read(n) for n in archive.namelist() if not n.endswith('/')}
    for n,data in files.items():
        if (ROOT/n).read_bytes()!=data:raise ValueError('Original payload changed: '+n)
    patterns=['README-BUOC-12.md','s12/*.py','s12/*.md','s12/audit/*',
              'study12/design.json','study12/design.sha256','study12/session-*.json',
              'study12/report/*.csv','study12/report/*.json','study12/report/figures/*',
              'study12/rows/*.json','study12/replays/*.json.gz','study12/audit/*']
    for pat in patterns:
        for p in ROOT.glob(pat):
            if p.is_file():files[p.relative_to(ROOT).as_posix()]=p.read_bytes()
    # Environment and source manifests are kept together with the new evidence.
    files[CHECKSUM]=''.join(sha(v)+'  '+k+'\n' for k,v in sorted(files.items())).encode()
    (ROOT/CHECKSUM).write_bytes(files[CHECKSUM])
    temp=target.with_suffix('.zip.tmp')
    with zipfile.ZipFile(temp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        for k,v in sorted(files.items()):z.writestr(k,v)
    temp.replace(target)
    result=sha(target.read_bytes())
    target.with_suffix('.zip.sha256').write_text(result+'  '+target.name+'\n',encoding='ascii')
    print(target, len(files),target.stat().st_size,result,flush=True)

if __name__=='__main__':main()

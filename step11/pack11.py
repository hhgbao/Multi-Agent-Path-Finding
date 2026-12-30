"""Bundle only the authenticated Step 10 entries and explicitly listed Step 11 evidence."""
import hashlib,zipfile,sys,uuid,subprocess,shutil
from pathlib import Path
from audit11 import ROOT,ORIGINAL,sha
source=ROOT.parent/'C9A-Step10-Confirmatory-Windows.zip'
target=ROOT.parent/'C9A-Step11-Results-Windows.zip'
def pack():
    assert sha(source.read_bytes())==ORIGINAL
    original=zipfile.ZipFile(source)
    entries={n:original.read(n) for n in original.namelist() if not n.endswith('/')}
    entries['evidence-step11/audit/step10-sums.txt']=entries.pop('SHA256SUMS.txt')
    for name in ['README-BUOC-11.md','evidence-step10/report/results.tex','evidence-step11/demo.html']:
        entries[name]=(ROOT/name).read_bytes()
    for pat in ['step11/*.py','step11/*.js','step11/*.md','step11/*.html','evidence-step10/report/fig11/*.png',
                'evidence-step11/audit/*.csv','evidence-step11/audit/*.json',
                'evidence-step11/figures/*.png','evidence-step11/figures/*.svg',
                'evidence-step11/tables/*.*','evidence-step11/traces/*.*','evidence-step11/traces/raw/*.json.gz',
                'evidence-step11/traces/raw/rows/*.json','evidence-step11/dev/*.json.gz','evidence-step11/dev/*.csv','evidence-step11/dev/checks.json']:
        for f in ROOT.glob(pat):
            if f.is_file(): entries[f.relative_to(ROOT).as_posix()]=f.read_bytes()
    entries['SHA256SUMS.txt']=''.join(sha(entries[name])+'  '+name+'\n' for name in sorted(entries)).encode()
    with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for k in sorted(entries):z.writestr(k,entries[k])
    digest=sha(target.read_bytes())
    target.with_suffix('.zip.sha256').write_text(digest+'  '+target.name+'\n',encoding='ascii')
    dest=ROOT.parent/('Step 11 check '+uuid.uuid4().hex[:6])
    dest.mkdir()
    with zipfile.ZipFile(target) as z:
        assert z.testzip() is None
        for n in z.namelist():
            if not (dest/n).resolve().is_relative_to(dest.resolve()):raise ValueError(n)
        z.extractall(dest)
    for line in (dest/'SHA256SUMS.txt').read_text().splitlines():
        h,k=line.split('  ',1);assert sha((dest/k).read_bytes())==h,k
    print('Archive checked',dest,len(entries),'entries',target.stat().st_size,digest,flush=True)
    subprocess.run([sys.executable,'-B','-X','utf8','step11/check11.py'],cwd=dest,check=True)
    subprocess.run([sys.executable,'-B','-X','utf8','step11/audit11.py','--zip',str(source)],cwd=dest,check=True)
    print('PASS',target,flush=True)
if __name__=='__main__':pack()

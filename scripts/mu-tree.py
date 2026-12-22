"""Reconstruct the pre-ANS tree from pinned objects, never change the upstream clones."""
import subprocess as sp, tempfile, os, re, sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

os.environ['GIT_TERMINAL_PROMPT']='0'
def git(repo,*args):
    return sp.check_output(['git','-C',repo,*args],text=True).strip()

def fetch(item):
    repo,sha,url=item
    if not repo.exists():
        sp.run(['git','init','-q','--bare',repo],check=True)
    if sp.run(['git','-C',repo,'cat-file','-e',sha+'^{commit}'],stderr=sp.DEVNULL).returncode:
        if '--fetch' not in sys.argv:
            raise RuntimeError('missing '+sha)
        git(repo,'fetch','--no-tags','--depth=1',url,sha+':refs/heads/pin-'+sha)
    print(repo,sha,flush=True)

main=Path('upstream/paulsmir/apple_silicon_platforms_mu')
rows=Path('audit/mu-pre-ans.txt').read_text().splitlines()
tree=[('.',rows[0].split()[1],main)]
pending={}
for row in rows[1:]:
    if row.startswith('  nested'):
        _,sha,name=row.split()
        assert git(parentrepo,'rev-parse',parentrev+':'+name)==sha
        url=git(parentrepo,'config','--blob',parentrev+':.gitmodules','--get','submodule.'+name+'.url')
        if not re.fullmatch(r'https://github.com/(?:google|tianocore|devicetree-org|MIPI-Alliance|kkos|DMTF)/[\w.-]+',url):
            raise ValueError(url)
        repo=Path('upstream/mu-deps')/(url.split('/')[-1].removesuffix('.git')+'.git')
        pending[sha]=(repo,sha,url)
        tree.append((parent+'/'+name,sha,repo))
    else:
        parent,parentrev,r=row.split()
        parentrepo=Path(r)
        assert git(main,'rev-parse',tree[0][1]+':'+parent)==parentrev
        tree.append((parent,parentrev,parentrepo))
with ThreadPoolExecutor(4) as pool:
    list(pool.map(fetch,pending.values()))
dest=Path(tempfile.mkdtemp(dir='build',prefix='mu.')).resolve()
print(dest,flush=True)
for name,sha,repo in tree:
    target=dest/name
    target.mkdir(parents=True,exist_ok=True)
    assert target.resolve().is_relative_to(dest)
    with sp.Popen(['git','-C',repo,'archive',sha],stdout=sp.PIPE) as archive:
        sp.run(['tar','xf','-','-C',target],stdin=archive.stdout,check=True)
        if archive.wait(): raise RuntimeError(name)
print('OK',len(tree))

"""Read retained reports from GitHub Actions artifacts; never execute them."""
import io,json,os,zipfile
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.parse import urlparse
from urllib.error import HTTPError

def get(url,token=None):
    headers={'Accept':'application/vnd.github+json','User-Agent':'evalops-history'}
    if token: headers['Authorization']='Bearer '+token
    # urllib may forward Authorization on redirects. GitHub artifact URLs redirect
    # to signed storage; use gh CLI instead of sending tokens to storage hosts.
    with urlopen(Request(url,headers=headers),timeout=30) as res: return res.read()

def main():
    import subprocess
    repo=os.environ['GITHUB_REPOSITORY']; token=os.environ['GH_TOKEN']
    listing=json.loads(get(f'https://api.github.com/repos/{repo}/actions/artifacts?per_page=100',token))
    root=Path('history');root.mkdir(exist_ok=True); count=0
    for a in listing['artifacts']:
        if not a['name'].startswith('evaluation-') or a['expired']: continue
        run=a.get('workflow_run') or {}; rid=run.get('id')
        if not rid or str(rid)==os.getenv('GITHUB_RUN_ID'): continue
        try:
            dest=root/str(a['id']);dest.mkdir(exist_ok=True)
            subprocess.run(['gh','run','download',str(rid),'--repo',repo,'--name',a['name'],'--dir',str(dest)],check=True,timeout=60,stdout=subprocess.DEVNULL)
            # Only report JSON is consumed by dashboard; discard other files.
            report=dest/'report.json'; obj=json.loads(report.read_text())
            if not isinstance(obj.get('metrics'),dict) or not isinstance(obj.get('cases'),list): raise ValueError('Invalid report')
            count+=1
            if count>=30: break
        except (OSError,ValueError,subprocess.SubprocessError):
            import shutil; shutil.rmtree(dest,ignore_errors=True)
            print(f'Skipped unavailable artifact {a["id"]}')
    print(f'Retrieved {count} retained reports')
if __name__=='__main__': main()

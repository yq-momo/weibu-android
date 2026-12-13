"""Private Codespaces supervisor; only run exact CI-green commits.
Default follows main. Explicit --ref opts into a development candidate.
No production data, no publishing, no git push.
"""
import argparse, http.client, json, os, re, secrets, signal, subprocess, sys, tempfile, time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
REPO='yq-momo/weibu-android'
WORKFLOW='.github/workflows/preview-ci.yml'
SHA_RE=re.compile(r'[0-9a-f]{40}')

def valid_ref(ref):
    if ref == 'main':
        return True
    if not re.fullmatch(r'(?:dev|fix|integration)/[A-Za-z0-9][A-Za-z0-9._/-]*', ref):
        return False
    return ('..' not in ref and not ref.endswith('.') and
            all(part and not part.startswith('.') and not part.endswith('.lock')
                for part in ref.split('/')))

def choose_run(runs,sha,ref):
    """Use latest matching push run; never substitute an older success."""
    eligible=[r for r in runs if r.get('head_sha')==sha and r.get('head_branch')==ref
              and r.get('event')=='push' and r.get('path','').split('@')[0]==WORKFLOW]
    if not eligible:
        return None,'no matching push CI'
    latest=max(eligible,key=lambda r:(r.get('run_number',0),r.get('run_attempt',0),r.get('id',0)))
    if latest.get('status')!='completed' or latest.get('conclusion')!='success':
        return None,'CI '+str(latest.get('conclusion') or latest.get('status'))
    return latest['id'],'CI passed'

def cmd(args, cwd=ROOT):
    return subprocess.check_output(args,cwd=cwd,text=True,stderr=subprocess.PIPE,timeout=90).strip()

def inspect_remote(ref):
    # Fetch only the named branch; use immutable FETCH_HEAD, not a moving working tree.
    cmd(['git','fetch','--no-tags','origin','refs/heads/'+ref])
    sha=cmd(['git','rev-parse','FETCH_HEAD'])
    if not SHA_RE.fullmatch(sha):
        raise RuntimeError('unexpected commit identity')
    raw=cmd(['gh','api','--method','GET',f'repos/{REPO}/actions/workflows/preview-ci.yml/runs',
             '-f','head_sha='+sha,'-f','branch='+ref,'-f','event=push','-f','per_page=30'])
    run,status=choose_run(json.loads(raw)['workflow_runs'],sha,ref)
    return sha,run,status

def private_token(path):
    if os.name != 'posix':
        raise RuntimeError('private preview requires POSIX file permissions')
    if not path.exists():
        try:
            fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,'w') as f:f.write(secrets.token_urlsafe(32))
        except FileExistsError:pass
    if path.is_symlink() or path.stat().st_mode & 0o077:
        raise RuntimeError('preview secret must be private')
    token=path.read_text().strip()
    if not re.fullmatch(r'[A-Za-z0-9_-]{43,128}',token):raise RuntimeError('invalid preview secret')
    return token

def write_status(path,sha,status):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps({'remote_sha':sha,'remote_status':status}))
    os.replace(tmp,path)

def child_env(token,ref,sha,run,status_file,fixture):
    env={k:v for k,v in os.environ.items() if k in ('PATH','HOME','LANG','LC_ALL','TZ','CODESPACE_NAME','GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN')}
    env.update(WEIBU_PREVIEW_TOKEN=token,WEIBU_PREVIEW_REF=ref,WEIBU_PREVIEW_SHA=sha,
               WEIBU_PREVIEW_RUN=str(run),WEIBU_PREVIEW_STATUS_FILE=str(status_file),
               WEIBU_FIXTURE=fixture,PYTHONUTF8='1')
    return env

class Child:
    def __init__(self,sha):
        self.sha=sha
        self.tmp=tempfile.TemporaryDirectory(prefix='weibu-preview-checkout-')
        self.path=Path(self.tmp.name)/'checkout'
        self.process=None
        try:
            cmd(['git','worktree','add','--detach',str(self.path),sha])
            if cmd(['git','rev-parse','HEAD'],self.path)!=sha or not (self.path/'tests/private_preview_server.py').is_file():
                raise RuntimeError('candidate lacks preview service or has wrong SHA')
        except BaseException:
            self.close()
            raise
    def start(self,env):
        self.process=subprocess.Popen([sys.executable,'tests/private_preview_server.py'],cwd=self.path,env=env)
        for _ in range(60):
            if self.process.poll() is not None:break
            c=http.client.HTTPConnection('127.0.0.1',8765,timeout=1)
            try:
                c.request('GET','/api/preview-info',headers={'X-Weibu-Session':env['WEIBU_PREVIEW_TOKEN']})
                r=c.getresponse()
                if r.status==200 and json.loads(r.read()).get('sha')==self.sha:return
            except (OSError,ValueError,http.client.HTTPException):pass
            finally:c.close()
            time.sleep(.25)
        raise RuntimeError('preview child did not report expected SHA')
    def close(self):
        if self.process and self.process.poll() is None:
            self.process.send_signal(signal.SIGINT)
            try:self.process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                self.process.kill();self.process.wait()
        if self.path.exists():
            subprocess.run(['git','worktree','remove','--force',str(self.path)],cwd=ROOT,check=False,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        self.tmp.cleanup()

def lock_supervisor(lock):
    # The deployed supervisor runs in a private Linux Codespace.
    import fcntl
    try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:raise SystemExit('another preview supervisor is running')


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--ref',default='main',help='main or explicit dev/fix/integration branch')
    p.add_argument('--fixture',choices=['empty','typical','full'],default='typical')
    p.add_argument('--watch',action='store_true',help='check every 120s and restart on newly verified commit; resets test data')
    a=p.parse_args()
    if not valid_ref(a.ref):p.error('invalid preview branch')
    if not os.environ.get('CODESPACE_NAME') or not os.environ.get('GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN'):
        p.error('private Codespace required')
    origin=cmd(['git','remote','get-url','origin'])
    if origin.rstrip('/').removesuffix('.git') not in ('https://github.com/'+REPO,'git@github.com:'+REPO,'ssh://git@github.com/'+REPO):
        p.error('unexpected git remote; use original repository')
    cmd(['git','worktree','prune'])
    state=Path.home()/'.local/state/weibu-preview'
    state.mkdir(parents=True,exist_ok=True,mode=0o700)
    state.chmod(0o700)
    token=private_token(state/'session')
    status_file=state/'status.json'
    with (state/'lock').open('a') as lock:
        lock_supervisor(lock)
        current=None
        try:
            while True:
                try:
                    sha,run,status=inspect_remote(a.ref)
                except (OSError,ValueError,KeyError,RuntimeError,subprocess.SubprocessError):
                    sha,run,status='unknown',None,'cannot verify remote CI'
                write_status(status_file,sha,status)
                if run and (not current or current.sha!=sha):
                    next_child=Child(sha)
                    try:
                        if current:current.close();current=None
                        next_child.start(child_env(token,a.ref,sha,run,status_file,a.fixture))
                    except BaseException:
                        next_child.close()
                        raise
                    current=next_child
                    print('Preview running verified commit '+sha,flush=True)
                    print('Preview is ready. Open and bookmark the private port URL:',flush=True)
                    print('https://'+os.environ['CODESPACE_NAME']+'-8765.'+os.environ['GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN']+'/',flush=True)
                if not current:
                    if a.watch:
                        print('Waiting for an exact successful main push CI: '+status,flush=True)
                        time.sleep(120)
                        continue
                    raise SystemExit('No verified current preview: '+status+'; choose explicit verified candidate or wait for main CI.')
                if not a.watch:
                    returncode=current.process.wait()
                    if returncode:
                        raise SystemExit(returncode)
                    break
                for _ in range(120):
                    if current.process.poll() is not None:
                        print('Preview process exited; restarting the same verified commit.',flush=True)
                        current.close()
                        current=None
                        break
                    time.sleep(1)
        except KeyboardInterrupt:pass
        finally:
            if current:current.close()

if __name__=='__main__':main()

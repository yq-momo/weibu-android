"""Disposable private Codespaces preview. Never use production data or keys."""
import os, shutil, sqlite3, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT),str(ROOT/'modules')]
from server import Handler, make_server
from gateway import GatewayBusiness, init_db

PORT=8765
name=os.environ.get('CODESPACE_NAME','')
domain=os.environ.get('GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN','')


class PreviewHandler(Handler):
    def do_POST(self):
        # Only the exact authenticated forwarded origin, never arbitrary origins.
        # The original handler assumes loopback HTTP; translate only after checking.
        if self.headers.get('Origin') != self.server.preview_origin:
            return self.reply(403,{'error':'preview origin required'})
        if self.path not in ('/api/command','/api/chat','/api/chat-jobs','/api/approvals','/api/ai-permissions','/api/product-feedback'):
            return self.reply(403,{'error':'disabled in disposable preview'})
        self.headers.replace_header('Origin','http://'+self.headers.get('Host',''))
        return super().do_POST()

def copy_empty_seed(path, source=None):
    shutil.copyfile(source or ROOT/'weibu-v0.10.sqlite',path)
    # Refuse a populated seed instead of sharing historical/private records.
    with sqlite3.connect(path) as c:
        allowed={'general_rules','app_state','sqlite_sequence'}
        for (table,) in c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
            if table not in allowed and c.execute('SELECT 1 FROM "'+table.replace('"','""')+'" LIMIT 1').fetchone():
                raise RuntimeError('Nonempty seed rejected: '+table)
        state=c.execute('SELECT revision,target_intensity,timezone FROM app_state WHERE id=1').fetchone()
        if state != (0,None,None) or c.execute('SELECT count(*) FROM app_state').fetchone()[0] != 1:
            raise RuntimeError('Nondefault app state rejected')

def seed(path):
    copy_empty_seed(path)
    init_db(path)
    b=GatewayBusiness(path)
    try:
        i=b.command('createItem',{'title':'预览：整理化学笔记'},'p-i',b.rev())['itemId']
        a=b.command('createAction',{'itemId':i,'title':'整理一页课堂笔记','minutes':25},'p-a',b.rev())['actionId']
        b.command('schedule',{'day':b.today(),'actionIds':[a],'baseline':True},'p-s',b.rev())
        b.command('createItem',{'title':'预览：周末阅读计划','status':'suspended'},'p-h',b.rev())
    finally:
        b.c.close()

if __name__=='__main__':
    if not name or not domain:
        raise SystemExit('Run only inside a private GitHub Codespace.')
    origin=f'https://{name}-{PORT}.{domain}'
    with tempfile.TemporaryDirectory(prefix='weibu-private-preview-') as td:
        db=Path(td)/'demo.sqlite'
        seed(db)
        s=make_server(db,port=PORT,model=None,config_path=None,release_channel='')
        s.RequestHandlerClass=PreviewHandler
        s.preview_origin=origin
        print('Private forwarded port 8765; confirm visibility PRIVATE before opening.',flush=True)
        print(origin+'/?session='+s.token,flush=True)
        print('Disposable synthetic data, no AI key or update channel. Ctrl-C resets on next launch.',flush=True)
        try: s.serve_forever()
        except KeyboardInterrupt: pass
        finally: s.server_close()

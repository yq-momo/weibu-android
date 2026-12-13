"""Disposable private Codespaces preview. Never use production data or keys."""
import os, sys, tempfile, json, html, re
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT),str(ROOT/'modules')]
from server import Handler, make_server
from preview_fixtures import copy_empty_seed, build_fixture

PORT=8765
name=os.environ.get('CODESPACE_NAME','')
domain=os.environ.get('GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN','')


class PreviewHandler(Handler):
    def do_GET(self):
        from urllib.parse import urlsplit, parse_qs
        import hmac
        u=urlsplit(self.path)
        if u.path=='/' and not parse_qs(u.query).get('session'):
            # The Codespaces port is private; the stable bookmark redirects to the
            # tokenized preview landing page without exposing the token in the URL users save.
            location='/preview?session='+self.server.token
            self.send_response(302);self.send_header('Location',location)
            self.send_header('Cache-Control','no-store');self.send_header('Referrer-Policy','no-referrer')
            self.send_header('Content-Length','0');self.end_headers();return
        if u.path=='/api/model-config':
            if not self.authorized(): return self.reply(403,{'error':'session required'})
            return self.reply(200,{'configured':False,'readOnly':True})
        if u.path=='/api/preview-info':
            if not self.authorized(): return self.reply(403,{'error':'session required'})
            return self.reply(200,info(self.server))
        if u.path=='/preview':
            token=parse_qs(u.query).get('session',[''])[0]
            if not hmac.compare_digest(token,self.server.token):
                return self.reply(403,{'error':'session required'})
            m=info(self.server)
            esc=lambda x:html.escape(str(x),quote=True)
            status=esc(m.get('remote_status','not checked'))
            body=('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
                  '<title>微步开发预览</title><style>body{font:16px system-ui;max-width:34rem;margin:3rem auto;padding:1rem;line-height:1.6}code{overflow-wrap:anywhere}a{display:inline-block;padding:1rem 0}</style>'
                  '<h1>微步 · 开发预览</h1><p>测试数据，非正式产品。更新会重置数据。</p>'
                  '<p>运行分支：'+esc(m.get('ref','unknown'))+'<br>运行提交：<code>'+esc(m.get('sha','unknown'))+'</code>'
                  '<br>验收运行：'+esc(m.get('verified_run','unverified'))+'<br>远程最新：<code>'+esc(m.get('remote_sha','unknown'))+'</code>'
                  '<br>同步状态：'+status+'</p><a href="/?session='+esc(token)+'">打开真实微步</a>'
                  '<p>刷新此页查看同步状态。</p>').encode()
            self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8')
            self.send_header('Referrer-Policy','no-referrer');self.send_header('Cache-Control','no-store')
            self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
            self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body);return
        return super().do_GET()

    def do_POST(self):
        # Only the exact authenticated forwarded origin, never arbitrary origins.
        # The original handler assumes loopback HTTP; translate only after checking.
        if self.headers.get('Origin') != self.server.preview_origin:
            return self.reject_post(403,{'error':'preview origin required'})
        if self.path not in ('/api/command','/api/chat','/api/chat-submit','/api/chat-cancel-outbox','/api/chat-seen','/api/chat-jobs','/api/approvals','/api/ai-permissions','/api/product-feedback','/api/reflections'):
            return self.reject_post(403,{'error':'disabled in disposable preview'})
        self.headers.replace_header('Origin','http://'+self.headers.get('Host',''))
        return super().do_POST()

def seed(path):
    return build_fixture(path, 'typical')

def info(s):
    meta=dict(getattr(s,'preview_metadata',{}))
    status_file=getattr(s,'preview_status_file',None)
    if status_file:
        try:
            status=json.loads(Path(status_file).read_text())
            meta.update({k:status[k] for k in ('remote_sha','remote_status') if k in status})
        except (OSError,ValueError,TypeError):
            pass
    return meta

if __name__=='__main__':
    if not name or not domain:
        raise SystemExit('Run only inside a private GitHub Codespace.')
    origin=f'https://{name}-{PORT}.{domain}'
    with tempfile.TemporaryDirectory(prefix='weibu-private-preview-') as td:
        db=Path(td)/'demo.sqlite'
        build_fixture(db,os.environ.get('WEIBU_FIXTURE','typical'))
        s=make_server(db,port=PORT,model=None,config_path=None,release_channel='')
        s.RequestHandlerClass=PreviewHandler
        s.preview_origin=origin
        token=os.environ.get('WEIBU_PREVIEW_TOKEN')
        if token:
            if not re.fullmatch(r'[A-Za-z0-9_-]{43,128}',token):
                raise SystemExit('Invalid private preview token')
            s.token=token
        s.preview_metadata={'ref':os.environ.get('WEIBU_PREVIEW_REF','manual'),
            'sha':os.environ.get('WEIBU_PREVIEW_SHA','unknown'),
            'verified_run':os.environ.get('WEIBU_PREVIEW_RUN','unverified')}
        s.preview_status_file=os.environ.get('WEIBU_PREVIEW_STATUS_FILE')
        print('Private port 8765; confirm visibility PRIVATE. Do not share session URL.',flush=True)
        # Supervisor prints the stable entry once; direct legacy launch prints its own.
        if not token: print(origin+'/?session='+s.token,flush=True)
        try: s.serve_forever()
        except KeyboardInterrupt: pass
        finally: s.server_close()

"""Local-only product feedback and opt-in release metadata checks."""
import json, re, sqlite3, urllib.request, urllib.parse, urllib.error
from datetime import datetime, timezone
from pathlib import Path

VERSION_NAME='0.1-rc7'
VERSION_CODE=7
PACKAGE='com.weibu.local'
MAX_MANIFEST=65536
MAX_FEEDBACK=16000

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def stamp():return datetime.now(timezone.utc).isoformat(timespec='seconds')
def connect(db):
    c=sqlite3.connect(db,timeout=10);c.row_factory=sqlite3.Row;return c

def init_feedback(db):
    c=connect(db)
    try:
        with c:c.execute('CREATE TABLE IF NOT EXISTS product_feedback(id TEXT PRIMARY KEY, text TEXT NOT NULL, created_at TEXT NOT NULL, version_name TEXT NOT NULL, version_code INTEGER NOT NULL)')
    finally:c.close()

def record_feedback(db,p,version):
    if set(p)!={'id','text'} or not isinstance(p['id'],str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',p['id']) or not isinstance(p['text'],str) or not p['text'].strip() or len(p['text'])>MAX_FEEDBACK:raise ValueError('invalid feedback')
    c=connect(db)
    try:
        with c:
            c.execute('BEGIN IMMEDIATE')
            old=c.execute('SELECT * FROM product_feedback WHERE id=?',(p['id'],)).fetchone()
            if old:
                if old['text']!=p['text']:raise ValueError('feedback id reused')
                return dict(old)
            c.execute('INSERT INTO product_feedback VALUES(?,?,?,?,?)',(p['id'],p['text'],stamp(),version['versionName'],version['versionCode']))
            return dict(c.execute('SELECT * FROM product_feedback WHERE id=?',(p['id'],)).fetchone())
    finally:c.close()

def feedback_rows(db):
    c=connect(db)
    try:return [dict(r) for r in c.execute('SELECT * FROM product_feedback ORDER BY created_at,id')]
    finally:c.close()

def export_feedback(db):
    rows=feedback_rows(db)
    lines=['# 微步使用建议','',f'导出时间（UTC）：{stamp()}',f'记录数：{len(rows)}','', '仅包含通过专门反馈入口保存的用户原话；不包含任务、聊天、个人认知或模型配置。','']
    for n,r in enumerate(rows,1):
        lines.extend([f'## {n}. {r["created_at"]}',f'版本：{r["version_name"]}（{r["version_code"]}）',f'记录 ID：{r["id"]}','',*['    '+s for s in r['text'].split('\n')],''])
    return {'count':len(rows),'filename':'weibu-feedback-'+datetime.now(timezone.utc).strftime('%Y%m%d')+'.md','text':'\n'.join(lines)+'\n'}

def https_url(value):
    if not isinstance(value,str) or len(value)>2048 or '\\' in value or any(ord(x)<33 or ord(x)==127 for x in value):raise ValueError('invalid url')
    u=urllib.parse.urlsplit(value)
    if u.scheme!='https' or not u.hostname or u.username or u.password or u.fragment or u.port not in (None,443):raise ValueError('HTTPS release URL required')
    return value

def channel_from_file(path):
    try:
        p=json.loads(Path(path).read_text(encoding='utf-8'));url=p['manifestUrl']
        return https_url(url) if url else ''
    except (OSError,ValueError,TypeError,KeyError,AttributeError):return ''

def check_update(version,channel,opener=None):
    if not channel:return {'status':'not_configured','message':'尚未配置更新发布渠道；请从原发布者获取新版 APK。'}
    try:
        https_url(channel)
        req=urllib.request.Request(channel,headers={'Accept':'application/json','User-Agent':'Weibu-Update/1'})
        opener=opener or urllib.request.build_opener(NoRedirect()).open
        with opener(req,timeout=8) as r:
            raw=r.read(MAX_MANIFEST+1)
        if len(raw)>MAX_MANIFEST:raise ValueError('manifest too large')
        m=json.loads(raw)
        if not isinstance(m,dict) or type(m.get('schemaVersion')) is not int or m.get('schemaVersion')!=1 or m.get('applicationId')!=PACKAGE:raise ValueError('invalid release manifest')
        code=m['versionCode'];name=m['versionName'];notes=m['notes'];url=https_url(m['downloadUrl'])
        if type(code) is not int or not 0<code<=2100000000 or not isinstance(name,str) or not re.fullmatch(r'[A-Za-z0-9._-]{1,64}',name) or not isinstance(notes,str) or len(notes)>12000:raise ValueError('invalid release fields')
        current=version['versionCode']
        if code<=current:return {'status':'current' if code==current else 'channel_older','message':'当前版本已是发布渠道最新版本。' if code==current else '发布渠道版本低于当前安装版本，不建议降级。'}
        return {'status':'available','versionCode':code,'versionName':name,'notes':notes,'downloadUrl':url,'message':'发现新版本。请从原发布渠道下载并覆盖安装。'}
    except (OSError,ValueError,TypeError,KeyError,AttributeError,urllib.error.URLError):return {'status':'error','message':'无法验证更新信息，请稍后重试；当前版本仍可正常使用。'}

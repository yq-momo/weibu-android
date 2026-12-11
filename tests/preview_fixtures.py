"""Reusable synthetic fixtures: no personal records, keys or production writes."""
import shutil, sqlite3
from contextlib import closing
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def copy_empty_seed(path, source=None):
    shutil.copyfile(source or ROOT/'weibu-v0.10.sqlite',path)
    # Refuse a populated seed instead of sharing historical/private records.
    with closing(sqlite3.connect(path)) as c:
        allowed={'general_rules','app_state','sqlite_sequence'}
        for (table,) in c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
            if table not in allowed and c.execute('SELECT 1 FROM "'+table.replace('"','""')+'" LIMIT 1').fetchone():
                raise RuntimeError('Nonempty seed rejected: '+table)
        state=c.execute('SELECT revision,target_intensity,timezone FROM app_state WHERE id=1').fetchone()
        if state != (0,None,None) or c.execute('SELECT count(*) FROM app_state').fetchone()[0] != 1:
            raise RuntimeError('Nondefault app state rejected')


def build_fixture(path, scenario='typical'):
    from gateway import GatewayBusiness, init_db
    if scenario not in ('empty','typical','full'):
        raise ValueError('unknown fixture')
    copy_empty_seed(path)
    init_db(path)
    b=GatewayBusiness(path)
    try:
        if scenario=='empty':
            return {'action_ids':[]}
        item=b.command('createItem',{'title':'预览测试事项'},'fixture-i',b.rev())['itemId']
        ids=[]
        for n in range(8 if scenario=='full' else 1):
            a=b.command('createAction',{'itemId':item,'title':'预览测试行动' if n==0 else f'预览行动 {n+1}','minutes':25},f'fixture-a-{n}',b.rev())['actionId']
            ids.append(a)
        b.command('schedule',{'day':b.today(),'actionIds':ids,'baseline':True},'fixture-s',b.rev())
        b.command('createItem',{'title':'预览待定事项','status':'suspended'},'fixture-hold',b.rev())
        return {'action_ids':ids}
    finally:
        b.c.close()

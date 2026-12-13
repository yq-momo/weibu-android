"""Reusable synthetic fixtures: no personal records, keys or production writes."""
import shutil
from pathlib import Path

from modules.seed_guard import require_empty_seed

ROOT=Path(__file__).resolve().parents[1]

def copy_empty_seed(path, source=None):
    shutil.copyfile(source or ROOT/'weibu-v0.10.sqlite',path)
    require_empty_seed(path)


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

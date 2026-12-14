"""A week of fictional activity for the local preview and mobile regression tests.

Only call before starting the test server. The temporary clock is process-wide.
"""
import datetime as dt
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo


def populate_week(path: Path) -> dict:
    from gateway import GatewayBusiness
    from service import now, uid

    if not path.is_file():
        raise FileNotFoundError('Expected a disposable copy of the empty seed.')
    business = GatewayBusiness(path)
    if business.rev() != 0 or business.c.execute('SELECT 1 FROM raw_inputs LIMIT 1').fetchone():
        business.c.close()
        raise ValueError('Refusing to add examples to an existing database.')
    today = dt.date.fromisoformat(business.today())
    zone = ZoneInfo('Asia/Shanghai')

    class DayClock(dt.datetime):
        instant = None

        @classmethod
        def now(cls, tz=None):
            return cls.instant.astimezone(tz) if tz else cls.instant.replace(tzinfo=None)

    def day(offset):
        return (today + dt.timedelta(days=offset)).isoformat()

    def command(kind, **payload):
        revision = business.rev()
        return business.command(kind, payload, f'week-{revision}', revision)

    def item(title, **fields):
        return command('createItem', title=title, **fields)['itemId']

    def add(group, title, minutes=None, criterion='', note=''):
        if group is None:
            return command('createSingleAction', title=title, minutes=minutes,
                           completionCriterion=criterion, note=note)['actionId']
        return command('createAction', itemId=group, title=title, minutes=minutes,
                       completionCriterion=criterion, note=note)['actionId']

    def plan(offset, *actions, baseline=False):
        command('schedule', day=day(offset), actionIds=list(actions), baseline=baseline)

    try:
        with patch('datetime.datetime', DayClock):
            def mark(offset, at):
                DayClock.instant = DayClock.combine(today + dt.timedelta(days=offset),
                                                   dt.time.fromisoformat(at), tzinfo=zone)

            # Fictional, dated completion receipts from the normal writer. A
            # missing day remains missing. Never prefill the candidate seed.
            # A few upstream entries make older weeks and a goal before
            # later optional work reachable in the offline preview as well.
            for offset, times in (
                (-13, (('16:27', '在堤边拾一片银杏叶'),)),
                (-10, (('09:16', '把旧家书放进相册'), ('19:23', '写下照片背面的日期'))),
                (-8, (('06:53', '到早市买一小束花'), ('12:09', '给窗边的兰花浇水'))),
            ):
                for n, (at, title) in enumerate(times):
                    mark(offset, at)
                    action = add(None, title)
                    plan(offset, action, baseline=n == 0)
                    command('complete', actionId=action)
            mark(-6, '06:30')
            book = item('周末读书会')
            photo = item('街巷影集')
            # Independent actions share no subject, even if they happen at home.
            week = (
                (('08:07', book, '读完《河的另一边》第一章'),
                 ('17:18', photo, '拍下石桥上的第一盏灯')),
                (('07:42', None, '给窗台的薄荷剪枝'),
                 ('11:16', book, '把碰面地点发给大家'),
                 ('16:34', photo, '沿河走一遍去老街的路'),
                 ('20:23', book, '写下想问作者的三个问题')),
                (('18:05', None, '给外婆寄出明信片'),),
                (('09:33', book, '和林岚商量领读分工'),
                 ('14:16', None, '把晾干的种子装进纸袋'),
                 ('18:44', photo, '拍下旧书店打烊时的橱窗')),
                (),
                (('07:26', None, '给外婆回电话'),
                 ('10:12', photo, '去老街补拍巷口的早点摊'),
                 ('13:45', book, '找出书里两次写到渡口的段落'),
                 ('17:32', photo, '从桥上拍一张落日'),
                 ('21:08', book, '把共读的页码发给大家')),
            )
            for offset, entries in enumerate(week, -6):
                for n, (at, group, title) in enumerate(entries):
                    mark(offset, at)
                    action = add(group, title)
                    plan(offset, action, baseline=n == 0)
                    command('complete', actionId=action)

        for label, start, end in [('和林岚逛花市', '09:00', '10:30'), ('读书会碰面', '15:00', '16:00')]:
            command('createCalendar', title=label, startsAt=f'{today}T{start}:00+08:00',
                    endsAt=f'{today}T{end}:00+08:00', timezone='Asia/Shanghai')

        returned = add(None, '把借来的书还到图书馆', 15)
        photos = add(photo, '选出老街的 6 张照片', 25, '按拍摄顺序排好，保留原片', '从周六拍的那一组里选。')
        write = add(book, '写一段开场白', 20, '用一个故事引出本期的书')
        prepare = add(None, '下楼扔垃圾')
        walk = add(photo, '沿河散步，看看傍晚的光', 30)
        plan(0, returned, baseline=True)
        plan(0, photos, baseline=True)
        plan(0, write, baseline=True)
        plan(0, prepare)
        plan(0, walk)
        command('complete', actionId=returned)
        plan(1, add(photo, '给照片配上简短的文字', 40))
        plan(1, add(book, '整理大家推荐的书单', 25))
        plan(2, add(photo, '打印第一组样片', 15))
        plan(2, add(None, '去市场买花', 20))
        # The synthetic week includes actual rough days, separate from
        # scheduled units. Seed them before serving the disposable database,
        # without fabricating a user conversation or a model's approval.
        with business.operation('user', 'fixtureDirection', 'synthetic-week'), business.tx():
            for offset, directions in (
                (3, ((photo, '看样片，定下影集的色调'), (book, '问问大家想聊哪一章'))),
                (4, ((photo, '看样片，定下影集的色调'), (book, '和领读人商量分工'))),
                (5, ((book, '给读书会留一段自由交流的时间'),)),
                (6, ((photo, '请老街的朋友翻翻初稿'), (book, '试读开场白'))),
            ):
                stamp = now()
                business.c.execute(
                    "INSERT INTO day_plans(day,precision,updated_at) VALUES(?,'rough',?)",
                    (day(offset),stamp))
                business.c.executemany(
                    "INSERT INTO day_directions(id,day,item_id,intended_outcome,updated_at) VALUES(?,?,?,?,?)",
                    [(uid(),day(offset),owner,text,stamp) for owner,text in directions])
            business.c.execute("UPDATE app_state SET revision=revision+1 WHERE id=1")
        pending = add(photo, '选一张照片做封面', 20, '先比较两种不同的裁切')
        add(None, '把旧杂志送去共享书架')
        item('春天的短途旅行', status='suspended', holdReason='等朋友确定假期，再一起选一趟慢车。')
        command('setKnowledge', content='我喜欢在上午做需要专注的事。', scope='planning')
        return dict(done=returned, edit=photos, pending=pending, unknown=prepare, today=str(today))
    finally:
        business.c.close()

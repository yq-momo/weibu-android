"""A week of fictional activity for the local preview and mobile regression tests.

Only call before starting the test server. The temporary clock is process-wide.
"""
import datetime as dt
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo


def populate_week(path: Path) -> dict:
    from gateway import GatewayBusiness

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
            mark(-6, '06:30')
            book = item('周末读书会')
            photo = item('街巷影集')
            home = item('日常生活')
            week = (
                (('08:07', book, '读完《河的另一边》第一章'),
                 ('17:18', photo, '拍下石桥上的第一盏灯')),
                (('07:42', home, '给窗台的薄荷剪枝'),
                 ('11:16', book, '把碰面地点发给大家'),
                 ('16:34', photo, '沿河走一遍去老街的路'),
                 ('20:23', book, '写下想问作者的三个问题')),
                (('18:05', home, '给外婆寄出明信片'),),
                (('09:33', book, '和林岚商量领读分工'),
                 ('14:16', home, '把晾干的种子装进纸袋'),
                 ('18:44', photo, '拍下旧书店打烊时的橱窗')),
                (),
                (('07:26', home, '给外婆回电话'),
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

        returned = add(home, '把借来的书还到图书馆', 15)
        photos = add(photo, '选出老街的 6 张照片', 25, '按拍摄顺序排好，保留原片', '从周六拍的那一组里选。')
        write = add(book, '写一段开场白', 20, '用一个故事引出本期的书')
        prepare = add(home, '给阳台的薄荷换盆')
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
        plan(2, add(home, '去市场买花', 20))
        pending = add(photo, '选一张照片做封面', 20, '先比较两种不同的裁切')
        add(home, '把旧杂志送去共享书架')
        item('春天的短途旅行', status='suspended')
        command('setKnowledge', content='我喜欢在上午做需要专注的事。', scope='planning')
        return dict(done=returned, edit=photos, pending=pending, unknown=prepare, today=str(today))
    finally:
        business.c.close()

// A reach always ends on the same weekday as today. Keep at most four
// older detail windows, all bound to a single visible business snapshot.
const upstream = new WeakMap();
let growthReach = 0;
const offsetOf = iso => Math.round((Date.parse(iso)-Date.parse(dateKey(0)))/86400000);
const weekEnd = offset => Math.ceil(offset/7)*7;
function firstReach() {
  let first = dateKey(0);
  for (const day of Object.keys(businessSnapshot.growth)) if (day < first) first = day;
  return weekEnd(offsetOf(first));
}
function validReach(end) {
  return Number.isInteger(end) && end <= 0 && end%7 === 0 && end >= firstReach();
}
function weekLabel(offset) {
  const start = date(offset-6), end = date(offset);
  return (start.getFullYear() !== date(0).getFullYear() ? start.getFullYear()+'年' : '')+
    dateLabel(offset-6)+' — '+(start.getFullYear() === end.getFullYear() ? '' : end.getFullYear()+'年')+
    dateLabel(offset);
}
function growthData(end = 0) {
  const snapshot = businessSnapshot;
  const older = upstream.get(snapshot)?.get(end);
  const unknown = snapshot?.raw.growthCoverage?.unknownDates || [];
  return Array.from({length:7},(_,i) => {
    const offset = end+i-6, day = dateKey(offset);
    const data = older?.get(day) || snapshot?.growth[day] || {p:null,a:null};
    return {...data, date:day, offset, unverified:unknown.includes(day) ||
      (!snapshot?.growth[day] && Boolean(snapshot?.raw.growthCoverage?.reason))};
  });
}
function haveWeek(end) {
  return end === 0 || upstream.get(businessSnapshot)?.has(end) ||
    !growthData(end).some(d => d.a);
}
const pendingWeeks = new WeakMap();
async function readWeek(end) {
  if (!validReach(end)) return false;
  if (haveWeek(end)) return true;
  const source = businessSnapshot, iso = dateKey(end);
  if (!pendingWeeks.has(source)) pendingWeeks.set(source,new Map());
  const pending = pendingWeeks.get(source);
  if (pending.has(end)) return pending.get(end);
  async function read() {
    try {
      const data = await window.weibuDataAdapter.recordedWeek(iso);
      if (source !== businessSnapshot) return false;
      if (data.revision !== source.revision || data.today !== source.today) {
        await refreshBusiness(true);
        notify('记录有更新，请重新选择日期。');
        return false;
      }
      if (data.reason || data.end !== iso || !Array.isArray(data.days) || data.days.length > 7)
        throw Error('unverified');
      const days = new Map(), known = growthData(end);
      for (const row of data.days) {
        const match = known.find(d => d.date === row.date);
        if (!match || match.a !== row.completedUnits || match.p !== row.plannedUnits ||
            match.goal !== row.goalMet || days.has(row.date)) throw Error('day mismatch');
        days.set(row.date,source.resolveDay(row));
      }
      if (known.some(d => d.a && !days.has(d.date))) throw Error('missing days');
      if (!upstream.has(source)) upstream.set(source,new Map());
      const cache = upstream.get(source);
      if (cache.size >= 4) cache.delete(cache.keys().next().value);
      cache.set(end,days);
      return true;
    } catch {
      if (source === businessSnapshot) notify('没能读到那一周，稍后可以再试。');
      return false;
    } finally {
      pending.delete(end);
    }
  }
  const work = read();
  pending.set(end,work);
  return work;
}

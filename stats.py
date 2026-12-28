import os,sys,sqlite3,pathlib,json,datetime,base64,time,collections
root=pathlib.Path(os.environ.get('CODEX_HOME') or pathlib.Path.home()/'.codex')
states=collections.OrderedDict()
# A single event is one plan snapshot. Don't combine a former Plus
# five-hour window with a new Pro weekly window (or vice versa).
quota=(0, '', {})
def record_limits(t,r):
    global quota
    if not r or r.get('limit_id')!='codex' or t<=quota[0]:
        return
    windows={w['window_minutes']:w for w in (r.get('primary'),r.get('secondary'))
             if w and w.get('window_minutes') in (300,10080)}
    plan=(r.get('plan_type') or '').lower()
    if not windows and not plan:
        return
    if not plan:
        plan=quota[1] or ('plus' if 300 in windows else '')
    quota=(t,plan,windows)

def remaining(now):
    stamp,plan,windows=quota
    def pct(minutes):
        w=windows.get(minutes) or {}
        val=w.get('used_percent')
        if not isinstance(val,(float,int)) or not 0<=val<=100:
            return '—'
        if now>=min(w.get('resets_at') or stamp+1800,stamp+1800):
            return '—'
        return f'{100-val:.0f}%'
    return ([pct(300)] if plan=='plus' else [])+[pct(10080)]

def ts(s):
    return datetime.datetime.fromisoformat(s).timestamp()
def read(f):
    if f not in states or f.stat().st_size<states[f]['pos']:
        states[f]=dict(pos=0,anchor=None,n=0,d=0,cache=0,inp=0,done=False)
    st=states[f]
    states.move_to_end(f)
    if len(states)>8: states.popitem(last=False)
    with f.open('rb') as stream:
        stream.seek(st['pos'])
        for line in stream:
            if not line.endswith(b'\n'):break
            st['pos']=stream.tell()
            if not any(w in line[:160] for w in (b'"event_msg"',b'"token_usage_record"',b'"response_item"')):continue
            try:o=json.loads(line)
            except ValueError:continue
            p=o['payload']; kind=o['type'];k=p.get('type','');t=ts(o['timestamp'])
            if k=='task_started':
                st.update(anchor=t,n=0,d=0,done=False,tid=p.get('turn_id'))
            elif k in ('task_complete','turn_aborted'):st['done']=True
            elif kind=='response_item' and k.endswith(('_output','_end')):
                st['anchor']=t
            elif kind=='token_usage_record' and st.get('tid')==p.get('turn_id'):
                delta=t-(st['anchor'] or t)
                if delta>0:
                    st['n']+=p['usage']['output_tokens'];st['d']+=delta
                st['anchor']=t
            elif k=='token_count':
                info=p.get('info') or {};u=info.get('total_token_usage')
                if u:st.update(inp=u['input_tokens'],cache=u['cached_input_tokens'])
                record_limits(t,p.get('rate_limits'))
    return st
def data(title):
    db=sqlite3.connect((root/'state_5.sqlite').as_uri()+'?mode=ro',uri=True,timeout=.2)
    try:
        rows=db.execute("select rollout_path from threads where coalesce(nullif(name,''),title)=? and agent_path is null and archived=0",(title,)).fetchall()
    finally:db.close()
    if len(rows)!=1 or not title:return ''
    st=read(pathlib.Path(rows[0][0]))
    # Prefer the most recent account reading, even when viewing an older thread.
    for path in sorted((root/'sessions').rglob('*.jsonl'),key=lambda f:f.stat().st_mtime,reverse=True)[:2]:
        if path.stat().st_mtime<=quota[0]:continue
        with path.open('rb') as f:
            f.seek(max(0,path.stat().st_size-160000))
            for line in reversed(f.readlines()):
                if b'"token_count"' not in line[:160]:continue
                try:o=json.loads(line)
                except ValueError:continue
                r=o['payload'].get('rate_limits') or {}
                if r.get('limit_id')!='codex':continue
                record_limits(ts(o['timestamp']),r)
                break
    n=st['inp']
    speed=st['n']/st['d'] if st['d']>=.5 else 0
    v=f'{speed:.1f}' if 0<speed<1000 else (f'{speed:.0f}' if 1000<=speed<2000 else '—')
    if n>=999_995_000: inp=f'{n/1e9:.2f}B'
    elif n>=99_995_000: inp=f'{n/1e6:.1f}M'
    elif n>=999_950: inp=f'{n/1e6:.2f}M'
    else: inp=f'{n/1000:.1f}K'
    hit=f'{100*st["cache"]/n:.1f}%' if n else '—'
    if hit=='100.0%': hit='100%'
    return '|'.join([v,inp,hit]+remaining(time.time()))
if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf8')
    for line in sys.stdin:
        try:print(data(base64.b64decode(line).decode()),flush=True)
        except Exception:print('',flush=True)

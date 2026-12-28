"""Local-only, read-only Codex log reader. Time estimates use completed samples."""
import base64
import collections
import datetime
import json
import os
import pathlib
import sqlite3
import sys
import time

root = pathlib.Path(os.environ.get('CODEX_HOME') or pathlib.Path.home()/'.codex').resolve()
states = collections.OrderedDict()
tails = collections.OrderedDict()
recent = {}
TTL = 1800
DASH = '—'


def snapshot(t, limits):
    if not isinstance(limits, dict) or limits.get('limit_id') != 'codex':
        return None
    windows = {w['window_minutes']: (w.get('used_percent'), w.get('resets_at'))
               for w in (limits.get('primary'), limits.get('secondary'))
               if isinstance(w, dict) and w.get('window_minutes') in (300, 10080)}
    plan = str(limits.get('plan_type') or '').lower()
    # A five-hour window is not evidence of a Plus subscription.
    if windows or plan:
        return t, plan, windows


def remaining(now, quota):
    stamp, plan, windows = quota or (0, '', {})

    def pct(minutes):
        used, reset = windows.get(minutes, (None, None))
        if type(used) not in (float, int) or not 0 <= used <= 100:
            return DASH
        if not 0 <= now-stamp < TTL or (reset is not None and
                (type(reset) not in (int, float) or now >= reset)):
            return DASH
        return f'{100-used:.0f}%'
    return ([pct(300)] if plan == 'plus' else []) + [pct(10080)]


def parse(line):
    try:
        o = json.loads(line)
        p = o.get('payload') or {}
        if isinstance(p, dict):
            return datetime.datetime.fromisoformat(o['timestamp']).timestamp(), o['type'], p
    except (ValueError, KeyError, AttributeError, TypeError, OverflowError, OSError, RecursionError):
        pass
    return None


def reverse_lines(stream, length=None):
    """Read complete records backwards in blocks, including very long tool results."""
    end = stream.seek(0, 2) if length is None else length
    fragments = []
    partial = True
    while end:
        start = max(0, end-65536)
        stream.seek(start)
        parts = stream.read(end-start).split(b'\n')
        end = start
        if len(parts) == 1:
            fragments.append(parts[0])
            continue
        if not partial:
            yield parts[-1] + b''.join(reversed(fragments))
        partial = False
        yield from reversed(parts[1:-1])
        fragments = [parts[0]]
    if not partial and fragments:
        yield b''.join(reversed(fragments))


def latest(path, cutoff):
    stat = path.stat()
    key = (path, stat.st_ino, stat.st_size, stat.st_mtime_ns)
    if key in tails:
        tails.move_to_end(key)
        return tails[key]
    result = None
    with path.open('rb') as f:
        for line in reverse_lines(f):
            if b'"token_count"' not in line:
                continue
            rec = parse(line)
            if not rec or rec[2].get('type') != 'token_count':
                continue
            t, _, p = rec
            result = snapshot(t, p.get('rate_limits'))
            if result or t < cutoff:
                break
    tails[key] = result
    if len(tails) > 256:
        tails.popitem(last=False)
    return result


def account_snapshot(db, path, owner, now, current, columns):
    if not owner or 'updated_at_ms' not in columns:
        return current
    # Never cache the foreground file as 'other'. A truncate/rewrite or a
    # session switch must not resurrect its own old quota.
    key = (root, owner, path)
    due, other, offset = recent.get(key, (0, None, 0))
    if time.monotonic() >= due:
        if not offset:
            other = None
        # Bound file reads per foreground poll. Fetch one lookahead row and
        # resume next poll so busy subagents cannot permanently hide older data.
        batch = 16
        paths = db.execute("""select rollout_path,updated_at_ms from threads
            where creator_account_id=? and updated_at_ms>=? and rollout_path<>?
            order by updated_at_ms desc, rollout_path limit ? offset ?""",
            (owner, int((now-TTL-60)*1000), str(path), batch+1, offset)).fetchall()
        more = len(paths) > batch
        for raw, updated in paths[:batch]:
            # Preserve a one-second margin for timestamp rounding.
            best = max((q[0] for q in (current, other) if q and q[0] <= now), default=0)
            if updated < (best-1)*1000:
                more = False
                break
            if not raw or pathlib.Path(raw) == path:
                continue
            try:
                item = latest(pathlib.Path(raw), now-TTL)
            except (OSError, ValueError):
                continue
            if item and (not other or item[0] > other[0]):
                other = item
        if len(recent) >= 8:
            recent.clear()
        recent[key] = (0 if more else time.monotonic()+10, other, offset+batch if more else 0)
    if current and (not other or current[0] >= other[0]):
        return current
    return other


def update(st, t, kind, p):
    k = p.get('type', '')
    if not isinstance(k, str):
        return
    if k == 'task_started':
        st.update(anchor=t, n=0, d=0, done=False, tid=p.get('turn_id'), seen=set())
    elif k == 'token_count':
        info = p.get('info')
        u = info.get('total_token_usage') if isinstance(info, dict) else None
        if isinstance(u, dict) and type(u.get('input_tokens')) is int:
            st.update(inp=u['input_tokens'], cache=u.get('cached_input_tokens'))
        item = snapshot(t, p.get('rate_limits'))
        if item and (not st['quota'] or t >= st['quota'][0]):
            st['quota'] = item
    elif st['done'] or (p.get('turn_id') and st['tid'] and p['turn_id'] != st['tid']):
        return
    elif k in ('task_complete', 'turn_aborted'):
        st['done'] = True
    elif kind == 'token_usage_record':
        rid = p.get('response_id')
        if isinstance(rid, str) and rid:
            if rid in st['seen']:
                return
            st['seen'].add(rid)
        usage = p.get('usage')
        n = usage.get('output_tokens') if isinstance(usage, dict) else None
        delta = t - st['anchor']
        if delta > 0 and type(n) is int and n > 0:
            st['n'] += n
            st['d'] += delta
        st['anchor'] = max(t, st['anchor'])
    else:
        item = p.get('item')
        completed = (k == 'item_completed' and isinstance(item, dict) and
                     item.get('type') in ('CommandExecution', 'McpToolCall', 'FileChange',
                         'ImageView', 'ContextCompaction', 'CollabAgentToolCall', 'DynamicToolCall'))
        if (kind == 'compacted' or completed or k.endswith(('_output', '_end')) or
                k in ('context_compacted', 'approval_response', 'request_user_input_response')):
            st['anchor'] = max(t, st['anchor'])


def cold_start(stream):
    """Find the latest turn plus the most recent preceding cumulative totals.

    Older turns never contribute to TPS. Offsets use complete LF-delimited
    records only, so an incomplete tail is still readable on the next refresh.
    """
    length = end = stream.seek(0, 2)
    # Locate the last LF, even when a tool is writing a large partial record.
    while end:
        start = max(0, end-65536)
        stream.seek(start)
        i = stream.read(end-start).rfind(b'\n')
        if i >= 0:
            end = start+i+1
            break
        end = start
    turn = totals = quota = False
    for line in reverse_lines(stream, length):
        end -= len(line)+1
        if b'"task_started"' not in line and b'"token_count"' not in line:
            continue
        rec = parse(line)
        if not rec:
            continue
        t, _, p = rec
        if p.get('type') == 'task_started':
            turn = True
        elif p.get('type') == 'token_count':
            info = p.get('info')
            totals |= isinstance(info, dict) and bool(info.get('total_token_usage'))
            quota |= bool(snapshot(t, p.get('rate_limits'))) or t < time.time()-TTL
        if turn and totals and quota:
            return max(0, end)
    return 0


def read(path):
    stat = path.stat()
    st = states.get(path)
    if (not st or stat.st_ino != st['ino'] or stat.st_size < st['size'] or
            (stat.st_size == st['size'] and stat.st_mtime_ns != st['mtime'])):
        st = states[path] = dict(pos=0, ino=stat.st_ino, n=0, d=0, inp=0, done=True,
                                 cache=None, quota=None, size=-1, mtime=-1)
    states.move_to_end(path)
    if len(states) > 8:
        states.popitem(last=False)
    if st['size'] == stat.st_size:
        return st
    with path.open('rb') as stream:
        if st['size'] == -1 and stat.st_size > 1024*1024:
            st['pos'] = cold_start(stream)
        stream.seek(st['pos'])
        for line in stream:
            if not line.endswith(b'\n'):
                break
            st['pos'] = stream.tell()
            rec = parse(line)
            if rec:
                update(st, *rec)
    st.update(size=stat.st_size, mtime=stat.st_mtime_ns)
    return st


def data(title):
    if not title:
        return ''
    db = sqlite3.connect((root/'state_5.sqlite').as_uri()+'?mode=ro', uri=True, timeout=.2)
    try:
        columns = {r[1] for r in db.execute('pragma table_info(threads)')}
        owner = 'creator_account_id' if 'creator_account_id' in columns else 'null'
        archived = 'archived' if 'archived' in columns else '0'
        rows = db.execute(f"""select rollout_path,{owner},{archived} as archive_rank from threads
            where coalesce(nullif(name,''),title)=? and agent_path is null
            order by archive_rank limit 2""", (title,)).fetchall()
        if len(rows) == 2 and rows[0][2] != rows[1][2]:
            rows = rows[:1]
        if len(rows) != 1 or not rows[0][0]:
            return ''
        path = pathlib.Path(rows[0][0])
        st = read(path)
        now = time.time()
        quota = account_snapshot(db, path, rows[0][1], now, st['quota'], columns)
    finally:
        db.close()
    n = st['inp']
    speed = st['n']/st['d'] if st['d'] >= .5 else 0
    v = f'{speed:.1f}' if 0 < speed < 999.95 else (f'{speed:.0f}' if 999.95 <= speed < 2000 else DASH)
    if n >= 999_995_000:
        inp = f'{n/1e9:.2f}B'
    elif n >= 99_995_000:
        inp = f'{n/1e6:.1f}M'
    elif n >= 999_950:
        inp = f'{n/1e6:.2f}M'
    else:
        inp = f'{n/1000:.1f}K' if n > 0 else DASH
    cache = st['cache']
    hit = f'{100*cache/n:.1f}%' if n and type(cache) is int and 0 <= cache <= n else DASH
    return '|'.join([v, inp, hit.replace('100.0%', '100%')] + remaining(now, quota))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf8')
    for line in sys.stdin:
        try:
            value = data(base64.b64decode(line).decode())
        except Exception:
            value = ''
        print(value, flush=True)

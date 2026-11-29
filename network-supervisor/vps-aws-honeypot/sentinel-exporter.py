#!/usr/bin/env python3
"""Read Cowrie JSON logs; export bounded aggregate metrics only."""
import os, json, sqlite3, time, threading, stat, re
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler
LOG=Path(os.environ.get('COWRIE_LOG_DIR','/run/sentinel-exporter-logs'))
DB=os.environ.get('SENTINEL_DB','/var/lib/sentinel-exporter/state.db')
EVENTS=set('command.input session.connect session.closed client.version client.kex command.success command.failed login.success login.failed session.file_download session.file_upload session.params log.closed client.size'.split())
EVENTS={'cowrie.'+e for e in EVENTS}|{'other'}
lock=threading.Lock(); snapshot=None

def collect(db):
    global snapshot
    paths=sorted(LOG.glob('cowrie.json.*'))+[LOG/'cowrie.json']
    for p in paths:
        if p.name!='cowrie.json' and not re.fullmatch(r'cowrie\.json\.\d{4}-\d{2}-\d{2}',p.name): continue
        try:
            fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        except FileNotFoundError: continue
        with os.fdopen(fd,'rb') as f:
            s=os.fstat(f.fileno())
            if not stat.S_ISREG(s.st_mode): continue
            key=f'{s.st_dev}:{s.st_ino}'
            row=db.execute('select pos from offsets where id=?',(key,)).fetchone()
            pos=row[0] if row and row[0]<=s.st_size else 0
            f.seek(pos)
            with db:
                for _ in range(10000):
                    line=f.readline(1048577)
                    if not line: break
                    if len(line)>1048576:
                        raise ValueError('Oversized log record; inspect log safely')
                    if not line.endswith(b'\n'): break
                    pos=f.tell()
                    try:
                        obj=json.loads(line); event=obj['eventid']
                        if not isinstance(event,str): raise ValueError()
                    except (ValueError,KeyError,TypeError):
                        db.execute('update errors set n=n+1');continue
                    event=event if event in EVENTS else 'other'
                    db.execute('update counts set n=n+1 where event=?',(event,))
                    sid=obj.get('session')
                    if isinstance(sid,str) and len(sid)<=128:
                        if event=='cowrie.session.connect': db.execute('insert or replace into sessions values (?,?)',(sid,time.time()))
                        elif event=='cowrie.session.closed': db.execute('delete from sessions where id=?',(sid,))
                db.execute('insert or replace into offsets values (?,?)',(key,pos))
    with db: db.execute('delete from sessions where seen<?',(time.time()-86400,))
    lines=['# TYPE cowrie_events_total counter']+[f'cowrie_events_total{{event="{e}"}} {n}' for e,n in db.execute('select event,n from counts order by event')]
    lines+=['# TYPE cowrie_active_sessions gauge',f'cowrie_active_sessions {db.execute("select count(*) from sessions").fetchone()[0]}','# TYPE cowrie_exporter_parse_errors_total counter',f'cowrie_exporter_parse_errors_total {db.execute("select n from errors").fetchone()[0]}']
    with lock: snapshot=('\n'.join(lines)+'\n').encode()

def worker():
    global snapshot
    db=sqlite3.connect(DB)
    db.executescript('create table if not exists offsets(id text primary key,pos integer);create table if not exists counts(event text primary key,n integer);create table if not exists sessions(id text primary key,seen real);create table if not exists errors(n integer);insert into errors select 0 where not exists(select 1 from errors);')
    with db: db.executemany('insert or ignore into counts values (?,0)',[(e,) for e in EVENTS])
    while True:
        try:
            if not (LOG/'cowrie.json').is_file(): raise FileNotFoundError('Current log unavailable')
            collect(db)
        except Exception as e:
            with lock: snapshot=None
            print(type(e).__name__,flush=True)
        time.sleep(5)
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path!='/metrics': self.send_error(404);return
        with lock: data=snapshot
        if data is None: self.send_error(503);return
        self.send_response(200);self.send_header('Content-Type','text/plain; version=0.0.4');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
    def log_message(self,*args): pass
if __name__=='__main__':
    threading.Thread(target=worker,daemon=True).start()
    HTTPServer((os.environ['SENTINEL_BIND'],9100),Handler).serve_forever()

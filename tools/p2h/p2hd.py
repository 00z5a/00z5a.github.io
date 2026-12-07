#!/usr/bin/env python3
"""p2hd.py -- keeps a Python with PyMuPDF/PIL already imported (importing them takes ~40 s on this machine)
and forks a fresh child for each request.  Start once:  python3 p2hd.py &   Use:  python3 fp.py script.py args..."""
import os, sys, socket, json, runpy, traceback, signal
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(__import__('site').getusersitepackages())
import fitz, PIL.Image, PIL.ImageDraw, PIL.ImageFont, difflib, unicodedata, html, collections, hashlib  # preload slow imports
SOCK = os.path.join(HERE, 'p2h.sock')
if os.path.exists(SOCK): os.unlink(SOCK)
srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
srv.bind(SOCK); srv.listen(32)
signal.signal(signal.SIGCHLD, signal.SIG_IGN)
print('p2hd ready', os.getpid(), flush=True)
while True:
    conn, _ = srv.accept()
    pid = os.fork()
    if pid:
        conn.close(); continue
    srv.close()
    code = 0
    try:
        data = b''
        while not data.endswith(b'\n'):
            ch = conn.recv(65536)
            if not ch: break
            data += ch
        req = json.loads(data)
        os.chdir(req.get('cwd') or HERE)
        os.dup2(conn.fileno(), 1); os.dup2(conn.fileno(), 2)
        sys.stdout = os.fdopen(1, 'w', buffering=1, closefd=False); sys.stderr = os.fdopen(2, 'w', buffering=1, closefd=False)
        sys.argv = [req['script']] + req.get('args', [])
        sys.path.insert(0, HERE)
        runpy.run_path(req['script'], run_name='__main__')
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
        if isinstance(e.code, str): print(e.code)
    except BaseException:
        traceback.print_exc(); code = 1
    try:
        sys.stdout.flush(); sys.stderr.flush()
        os.write(1, ('\n\x00EXIT:%d\n' % code).encode())
    except Exception: pass
    os._exit(code)

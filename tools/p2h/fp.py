#!/usr/bin/env python3
"""fp.py SCRIPT [ARGS...] -- run SCRIPT in the preloaded Python of p2hd.py (fast start). Same cwd, stdout, exit code."""
import os, sys, socket, json
HERE = os.path.dirname(os.path.abspath(__file__))
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
try: s.connect(os.path.join(HERE, 'p2h.sock'))
except Exception as e:
    sys.exit('p2hd is not running (start it: nohup python3 %s/p2hd.py > %s/p2hd.log 2>&1 &) : %s' % (HERE, HERE, e))
script = os.path.abspath(sys.argv[1])
s.sendall((json.dumps(dict(script=script, args=sys.argv[2:], cwd=os.getcwd())) + '\n').encode())
buf = b''
while True:
    ch = s.recv(65536)
    if not ch: break
    buf += ch
    i = buf.find(b'\n\x00EXIT:')
    if i < 0:
        keep = min(len(buf), 12)
        sys.stdout.buffer.write(buf[:len(buf) - keep]); sys.stdout.buffer.flush(); buf = buf[len(buf) - keep:]
    else:
        sys.stdout.buffer.write(buf[:i]); sys.stdout.buffer.flush(); buf = buf[i:]
tail = buf
if b'\x00EXIT:' in tail:
    code = int(tail.split(b'\x00EXIT:')[1].split(b'\n')[0] or 0)
else:
    sys.stdout.buffer.write(tail); code = 1
sys.exit(code)

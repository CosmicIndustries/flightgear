#!/usr/bin/env python3
"""freeze_diag.py PORT FGPID OUT: switch the electrics on one at a time in a running sim and check after each that
the sim still answers and its clock moves. On a hang, dump all thread backtraces with gdb into OUT.gdb."""
import socket, subprocess, sys, time
port, fgpid, out = int(sys.argv[1]), sys.argv[2], sys.argv[3]
log = open(out, "w")


def say(*a):
    print(*a, file=log, flush=True)


def get(p, timeout=15):
    try:
        s = socket.create_connection(("127.0.0.1", port), timeout)
        s.settimeout(timeout)
        s.sendall(b"data\r\n")
        time.sleep(0.2)
        s.sendall(("get %s\r\n" % p).encode())
        b = b""
        while b"\n" not in b:
            c = s.recv(4096)
            if not c:
                break
            b += c
        s.close()
        return b.decode(errors="replace").strip()
    except Exception as e:
        return "ERR %s" % type(e).__name__


def put(p, v):
    try:
        s = socket.create_connection(("127.0.0.1", port), 15)
        s.sendall(b"data\r\n")
        time.sleep(0.2)
        s.sendall(("set %s %s\r\n" % (p, v)).encode())
        time.sleep(0.5)
        s.close()
        return True
    except Exception as e:
        return False


def alive(tag):
    t1 = get("/sim/time/elapsed-sec")
    time.sleep(4)
    t2 = get("/sim/time/elapsed-sec")
    ok = not t1.startswith("ERR") and not t2.startswith("ERR") and t1 != t2
    say("%-34s elapsed %s -> %s  %s" % (tag, t1, t2, "ALIVE" if ok else "HUNG"))
    return ok


alive("as started")
for p, v in (("/controls/electrical/switches/battery", "true"),
             ("/controls/electrical/switches/alternator", "true"),
             ("/controls/electrical/switches/avionics-master", "true")):
    put(p, v)
    time.sleep(3)
    if not alive("after %s" % p.split("/")[-1]):
        say("gdb backtrace of fgfs pid %s:" % fgpid)
        g = subprocess.run(["gdb", "-batch", "-p", fgpid, "-ex", "thread apply all bt 25"],
                           capture_output=True, text=True, timeout=120)
        open(out + ".gdb", "w").write(g.stdout + "\n" + g.stderr)
        say("gdb exit %d, %d lines" % (g.returncode, g.stdout.count("\n")))
        break
for p in ("/instrumentation/G5/start", "/systems/electrical/outputs/G5", "/options/attitude-indicator"):
    say(p, "=", get(p))

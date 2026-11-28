import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import stopcall_check as sc

rows, n = sc.scan(os.path.join(os.path.dirname(__file__), "fixture"))
got = {(r[3], r[4]): r[0] for r in rows}
want = {("w", "Damp"): "UNRESOLVED", ("c", "stop"): "ok", ("p", "Damp"): "unknown",
        ("env", "Damp"): "untyped", ("bar", "stop"): "untyped", ("w2", "Damp"): "UNRESOLVED", ("ctl", "stop"): "ok"}
assert got == want, got
print("self-test ok: {} of {} verdicts as expected".format(len(want), len(want)))

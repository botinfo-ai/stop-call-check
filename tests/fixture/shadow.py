from fakeextlib import Progress   # the library's Progress, not bars.Progress
from robot import Wrapper


def a():
    env = Wrapper()
    return env


def b(env):
    env.Damp()        # expect untyped: a parameter, whatever a() called its own variable


def c():
    bar = Progress()
    bar.stop()        # expect untyped: Progress here is the imported library class


def d():
    w2 = None
    w2 = Wrapper()
    w2.Damp()         # expect UNRESOLVED: `= None` first says nothing


from msgs import Ctl              # re-exported by the repo's own package
ctl = Ctl()
ctl.stop()        # expect ok

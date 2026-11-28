class Base:
    def stop(self):
        pass


class Wrapper:                 # fully in this file, no Damp
    def __init__(self):
        self.client = None

    def Move(self, vx, vy, vyaw):
        pass


class Child(Base):             # stop() comes from Base
    pass


class Proxy:                   # forwards everything: may have Damp
    def __getattr__(self, name):
        return getattr(object(), name)


w = Wrapper()
c = Child()
p = Proxy()
w.Damp()      # expect UNRESOLVED
c.stop()      # expect ok
p.Damp()      # expect unknown

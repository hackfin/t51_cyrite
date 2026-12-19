"""boardlike.py -- the simulator with the limits of the t51-debug core (spec/debug.md G3, G4):
4 break points; internal RAM is known only where the program has written it since reset."""
import pdsim51


class BoardLike(pdsim51.SimBackend):
    max_breaks = 4

    def __init__(self):
        super().__init__()
        self.name += ', limits of the debug core'

    def reset(self):
        super().reset()
        be, mem = self, self.m.iram
        be.known = set()

        class Iram(bytearray):
            def __setitem__(s, k, v):
                be.known.add(k)
                bytearray.__setitem__(s, k, v)

        self.m.iram = Iram(mem)

    def read(self, space, addr, n):
        r = super().read(space, addr, n)
        if space == 'iram':
            r = [b if addr + i in self.known else None for i, b in enumerate(r)]
        return r

    def set_breaks(self, addrs):
        if len(set(addrs)) > self.max_breaks:
            raise pdsim51.BackendError('more than %d break points' % self.max_breaks)
        super().set_breaks(addrs)


def open_backend(arg):
    return BoardLike()

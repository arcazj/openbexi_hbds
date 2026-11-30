"""Minimum-hop traversal of realized, oriented object links in a pinned workspace."""

from collections import deque

from .language import fail


class ShortestPath:
    def __init__(self, compiler, ctx):
        self.c = compiler
        self.ws = compiler.ws
        self.ctx = ctx
        self.start, self.end, *self.via = [compiler.visit(t) for t in ctx.target()]
        if self.start.kind != "object" or self.end.kind != "object":
            fail(ctx, "Path endpoints must be objects")
        if any(p.kind not in ("classLink", "mixedLink", "hyperlink") for p in self.via):
            fail(ctx, "VIA requires relationship declarations")
        self.outgoing = not bool(ctx.INCOMING())
        self.incoming = bool(ctx.INCOMING() or ctx.EITHER())
        self.max_hops = int(ctx.UINT().getText()) if ctx.UINT() else None

    def neighbors(self, obj, permitted):
        def edges(role, reverse):
            for link in self.ws.hop(obj, role, True):
                if link[0] != "objectLink":
                    continue
                if permitted is not None and not any(
                    d[:2] in permitted
                    for field in ("objectLinkDefinition", "effectiveObjectLinkDefinition")
                    for d in self.ws.hop(link, field)
                ):
                    continue
                target = next(self.ws.hop(link, "linkSource" if reverse else "linkTarget"))
                yield (link[1], reverse, target[1]), (*link[:2], reverse), target

        found = list(edges("linkSource", False)) if self.outgoing else []
        if self.incoming:
            found.extend(edges("linkTarget", True))
        return sorted(found)

    def run(self, env):
        start = self.c.exactly(self.ctx, self.start.read(env), "Path start")
        end = self.c.exactly(self.ctx, self.end.read(env), "Path end")
        permitted = {self.c.exactly(self.ctx, plan.read(env), "VIA declaration")[:2] for plan in self.via}
        queue, previous = deque([(start, 0)]), {start: None}
        while queue and end not in previous:
            obj, depth = queue.popleft()
            if self.max_hops is not None and depth >= self.max_hops:
                continue
            for _, link, other in self.neighbors(obj, permitted if self.via else None):
                if other not in previous:
                    previous[other] = (obj, link)
                    queue.append((other, depth + 1))
                    if len(previous) > 100000:
                        fail(self.ctx, "Path search exceeds its object budget", "evaluation_limit")
        if end not in previous:
            return {"type": "path", "found": False, "hops": None, "objects": [], "links": []}
        objects, links = [end], []
        while previous[objects[-1]]:
            obj, link = previous[objects[-1]]
            objects.append(obj)
            links.append(link)
        return {
            "type": "path",
            "found": True,
            "hops": len(links),
            "objects": [self.ws.describe(o) for o in reversed(objects)],
            "links": [
                dict(self.ws.describe(l), direction="reverse" if l[2] else "forward") for l in reversed(links)
            ],
        }

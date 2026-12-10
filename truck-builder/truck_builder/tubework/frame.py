"""The member/joint graph (spec section 3): "members end on members, never cut off in mid-air", kept in code.

A member is a tube along a path (its centre line and radius). A mount is something on the truck an end may land on
(the body skin, a slider's top plate): a function telling whether a point is inside it or within `tol` of it. Each
member end must land on another member's surface, or in or on a mount; an end that lands on nothing is a free end,
and the check fails naming it. Ends that land on members get a joint record (where the weld bead goes).

Pure numpy, export or engine space alike (one space per graph).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import numpy as np

TOL = 0.002          # an end within 2 mm of a surface is on it (spec section 3)


@dataclass
class Member:
    name: str
    axis: np.ndarray            # (n, 3) centre line, from end 0 to end 1
    r: float
    closed: bool = False        # a closed loop has no ends

    def ends(self):
        return [] if self.closed else [(0, self.axis[0], self.axis[1]), (1, self.axis[-1], self.axis[-2])]


@dataclass
class Graph:
    members: list[Member] = field(default_factory=list)
    mounts: dict[str, Callable[[np.ndarray], bool]] = field(default_factory=dict)

    def add(self, name, axis, r, closed=False) -> Member:
        if any(m.name == name for m in self.members):
            raise ValueError(f"frame: two members named {name!r}")
        m = Member(name, np.asarray(axis, float), float(r), closed)
        self.members.append(m)
        return m

    def mount(self, name: str, inside: Callable[[np.ndarray], bool]) -> None:
        self.mounts[name] = inside


def seg_dist(p: np.ndarray, A: np.ndarray) -> float:
    """distance from a point to a polyline"""
    a, b = A[:-1], A[1:]
    ab = b - a
    t = np.clip(np.einsum("ij,ij->i", p - a, ab) / np.maximum(np.einsum("ij,ij->i", ab, ab), 1e-18), 0, 1)
    return float(np.linalg.norm(a + ab * t[:, None] - p, axis=1).min())


def joints(g: Graph, tol: float = TOL):
    """(joints, free ends). A joint: (member, end, landed-on). An end lands on a member when its centre is within
    that member's radius (+ tol) of its axis, so the tube's end is buried in it; on a mount when the end's centre
    point is inside the mount (or a point `tol` along the tube past the end is)."""
    found, free = [], []
    for m in g.members:
        for end, p, prev in m.ends():
            d = p - prev
            d = d / max(np.linalg.norm(d), 1e-12)
            on = None                                     # mounts first: two tubes meeting end to end on a
            for name, inside in g.mounts.items():         # plate must not count each other as their landing
                if inside(p) or inside(p + d * tol):
                    on = name
                    break
            if on is None:
                for o in g.members:
                    if o is not m and seg_dist(p, o.axis) <= o.r + tol:
                        on = o.name
                        break
            (found if on else free).append((m.name, end, on) if on else (m.name, end, tuple(np.round(p, 3))))
    return found, free


def check_free_ends(g: Graph, tol: float = TOL) -> list:
    """the joints; raises naming every free end (spec: a free end fails the build)"""
    found, free = joints(g, tol)
    if free:
        raise ValueError("free member ends (they land on nothing): " +
                         "; ".join(f"{n} end {e} at {p}" for n, e, p in free))
    return found


def triangles(parts) -> int:
    """triangles in [(cell, V, F)] once each face is fanned"""
    return sum(len(f) - 2 for _c, _v, F in parts for f in F)

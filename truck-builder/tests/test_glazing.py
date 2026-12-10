import numpy as np

from truck_builder import glazing as g

BOT = [(0.86, 0, 1.69), (0.83, 0.44, 1.68), (0.77, 0.73, 1.65), (0.53, 0.85, 1.64), (0.34, 0.86, 1.64)]
TOP = [(0.41, 0, 2.10), (0.40, 0.43, 2.08), (0.38, 0.70, 2.03), (0.36, 0.76, 2.00)]


def test_windscreen_is_symmetric_and_spans_its_edges():
    S = g.windscreen(BOT, TOP, [0.0, 0.02, 0.04], n=31, m=9)
    assert np.allclose(S[:, ::-1, 1], -S[:, :, 1], atol=1e-9)
    assert np.allclose(S[0, 15], BOT[0]) and np.allclose(S[-1, 15], TOP[0])
    assert np.allclose(S[0, -1], BOT[-1]) and np.allclose(S[-1, 0] * [1, -1, 1], TOP[-1])


def test_bow_pushes_the_middle_out_not_the_edges():
    flat = g.windscreen(BOT, TOP, [0.02] * 3, n=31, m=9)
    plain = g.windscreen(BOT, TOP, [0.0] * 3, n=31, m=9)
    assert np.allclose(flat[0], plain[0]) and np.allclose(flat[-1], plain[-1])
    d = flat[4, 15] - plain[4, 15]                             # the full bow, out along the raked glass
    assert abs(np.linalg.norm(d) - 0.02) < 1e-3 and d[0] > 0 and d[2] > 0


def test_normals_point_out_of_the_car():
    N = g.grid_normals(g.windscreen(BOT, TOP, [0.01] * 3))
    assert N[8, 24, 0] > 0.5                                   # middle: forward
    assert N[8, -1, 1] > 0.5 and N[8, 0, 1] < -0.5             # wraps: sideways


def test_fit_bow_recovers_a_known_bow():
    S = g.windscreen(BOT, TOP, [0.03] * 5, n=200, m=60)
    bow = g.fit_bow(S.reshape(-1, 3), BOT, TOP, n=10)
    assert np.allclose(bow[:7], 0.03, atol=0.004)


def test_sweep_and_side_light_close_their_faces():
    V, F = g.sweep([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [(0, 0, 1)] * 4, 0.02, 0.01, seg=8)
    assert len(V) == 32 and len(F) == 32
    (gV, gF), (cV, cF) = g.side_light((0.32, 0.87, 1.645), (0.34, 0.77, 1.985), (0.12, 0.78, 1.99), (0.10, 0.88, 1.63),
                                      0.018, 0.014, 0.03, 0.042)
    assert len(gF) == 6 and max(max(f) for f in cF) < len(cV)
    mV, mF = g.mirrored(gV, gF)
    assert np.allclose(mV[:, 1], -gV[:, 1]) and mF[0] == tuple(reversed(gF[0]))


def test_cage_is_one_tube_across_with_its_cross_bar_joined():
    from truck_builder import cage
    side = [(-0.64, 0.755, 1.45), (-0.44, 0.712, 2.015), (0.275, 0.712, 2.015)]
    cross = [(0.275, 0.712, 2.015), (0.285, 0.5, 2.048), (0.285, 0.0, 2.05)]
    leg = [(0.275, 0.712, 2.015), (0.20, 0.75, 1.45)]
    V, F = cage.build(side, cross, leg, 0.031, 0.09)
    parent = list(range(len(V)))
    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]; i = parent[i]
        return i
    for f in F:
        for a in f[1:]:
            parent[root(a)] = root(f[0])
    assert len({root(i) for i in range(len(V))}) == 3      # the loop, cross bar included, and two front legs
    bar = V[(V[:, 0] > 0.24) & (V[:, 2] > 2.0)]
    assert bar[:, 1].min() < -0.68 and bar[:, 1].max() > 0.68
    assert np.allclose(sorted(V[:, 1]), sorted(-V[:, 1]), atol=1e-9)
    assert V[:, 2].max() < 2.05 + 0.031 + 1e-6

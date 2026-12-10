"""Where every frame and every frame-to-axle part sits, in engine metres (x forward, y up, z left)."""

from __future__ import annotations


def shocks(r) -> list[tuple[str, str, float, float]]:
    """(name, axle, x, side z): ShockFL = front axle, left"""
    return [(f"Shock{a}{side}", a, c["shock"][0], sz * c["shock"][1])
            for a, c in r.coilover.items() for side, sz in (("L", 1), ("R", -1))]


def coils(r) -> list[tuple[str, str, float, float]]:
    """(name, axle, x, side z): CoilFL = front axle, left"""
    return [(f"Coil{a}{side}", a, c["coil"][0], sz * c["coil"][1])
            for a, c in r.coilover.items() for side, sz in (("L", 1), ("R", -1))]


def struts(r) -> list[dict]:
    """every part that joins the frame to an axle: top on the chassis, bot on the axle. None is
    on AutomaticIK: six rounds of IK on rigid parts all failed in game (11-02 to 11-05), and
    stock trucks draw these parts skinned (Saber's mod_scout: chassis, axles, shocks in one
    weighted mesh). See the driveline in BLENDER_SCRIPT."""
    out = [{"name": n, "axle": a, "top": [x, hz[1], z], "bot": [x, hz[0], z]}
           for group, hz in ((shocks(r), r.shock_z), (coils(r), r.coil_z)) for n, a, x, z in group]
    side = [("ShaftF", "F", r.shaft_a, r.shaft_b), ("ShaftR", "R", r.shaft_ra, r.shaft_rb)]
    side += [(f"Link{a}{tag}", a, (r.link_pivot_x[a], r.link_pivot_y, s * r.link_z), (r.link_perch_x[a], r.link_perch_y, s * r.link_z))
             for a in "FR" for tag, s in (("L", 1), ("R", -1))]
    return out + [{"name": n, "axle": a, "top": list(top), "bot": list(bot)} for n, a, top, bot in side]


# independent suspension (recipe "independent"): one bone per wheel, named as the Tatra 805's. Corner keys
# FL/FR/RL/RR; left = engine +z = export +y
CORNER_BONES = {"FL": "BoneAxleL1", "FR": "BoneAxleR1", "RL": "BoneAxleL2", "RR": "BoneAxleR2"}
STEER_BONES = {"FL": "BoneRackLeft", "FR": "BoneRackRight"}     # = the template's SteeringRack FrameSteerLeft/Right


def axle_nodes(r) -> list[dict]:
    """the axle bones: two solid axles, or with "independent" one bone at each wheel centre. The steering rack
    rides the front axle on a solid truck, the chassis on an independent one."""
    fx, rx, y = r.hub_f_x, r.hub_r_x, r.hub_y
    if not getattr(r, "independent", False):
        return [
            {"name": "BoneFF", "parent": "ChassisBone_cdt", "at": [fx, y, 0], "bone": True},
            {"name": "BoneRack", "parent": "BoneFF", "at": [fx - 0.2, y, 0], "bone": True},
            {"name": "BoneRackLeft", "parent": "BoneFF", "at": [fx - 0.2, y, 0.6], "bone": True},
            {"name": "BoneRackRight", "parent": "BoneFF", "at": [fx - 0.2, y, -0.6], "bone": True},
            {"name": "BoneRR", "parent": "ChassisBone_cdt", "at": [rx, y, 0], "bone": True},
        ]
    at = {"FL": [fx, y, r.track], "FR": [fx, y, -r.track], "RL": [rx, y, r.track], "RR": [rx, y, -r.track]}
    # the knuckle bones: <SteeringRack FrameSteerLeft/Right> turn these by the steer angle. As the Don 71's
    # BoneRackL/R (read from its mesh 11-21): each a child of its front wheel's bone, so it rides the suspension
    # and turns at the wheel's own pivot (the hub centre: the template sets no SteeringJointOffset). The front
    # knuckles are skinned to them (chassis_blender, STEER_BONES).
    return [{"name": CORNER_BONES[c], "parent": "ChassisBone_cdt", "at": at[c], "bone": True} for c in ("FL", "FR", "RL", "RR")] + [
        {"name": "BoneRack", "parent": "ChassisBone_cdt", "at": [fx - 0.2, y, 0], "bone": True},
        {"name": STEER_BONES["FL"], "parent": CORNER_BONES["FL"], "at": at["FL"], "bone": True},
        {"name": STEER_BONES["FR"], "parent": CORNER_BONES["FR"], "at": at["FR"], "bone": True},
    ]


def nodes(r) -> list[dict]:
    fx, rx, y = r.hub_f_x, r.hub_r_x, r.hub_y
    return [
        {"name": "ChassisBone_cdt", "parent": None, "at": list(r.root), "bone": True},
        *[{"name": n, "parent": "ChassisBone_cdt", "at": list(r.root), "src": n}
          for n in (["body"] if r.body_chunks == 1 else [f"body_{i}" for i in range(r.body_chunks)])],
        {"name": "frame", "parent": "ChassisBone_cdt", "at": list(r.root), "src": "frame"},
        *([{"name": "dash", "parent": "ChassisBone_cdt", "at": list(r.root), "src": "dash"}] if r.build_dash else []),
        {"name": "glass", "parent": "ChassisBone_cdt", "at": list(r.root), "src": "glass"},
        *([{"name": "interior", "parent": "ChassisBone_cdt", "at": list(r.root), "src": "interior"}] if r.interior else []),
        {"name": "case", "parent": "ChassisBone_cdt", "at": list(r.root), "src": "case"},
        *[{"name": m["frame"], "parent": "ChassisBone_cdt", "at": list(r.root), "src": m["frame"]} for m in (r.mirrors or [])],
        {"name": "cdt_body", "parent": "ChassisBone_cdt", "at": list(r.root),
         "box": r.cdt_body},
        {"name": "cdt_frame", "parent": "ChassisBone_cdt", "at": list(r.root),
         "box": r.cdt_frame},
        {"name": "cdt_bumper_r", "parent": "ChassisBone_cdt", "at": list(r.root),
         "box": [[r.bumper_r[1], r.bumper_r[2], -r.bumper_r[4]], [r.bumper_r[0], r.bumper_r[3], r.bumper_r[4]]]},
        *axle_nodes(r),
        {"name": "SteeringBone", "parent": "ChassisBone_cdt", "at": list(r.steer)},
        {"name": "_cockpit", "parent": "ChassisBone_cdt", "at": list(r.cockpit)},
    ]

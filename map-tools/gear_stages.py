"""gear_stages.py -- the gear-driven stages for build_objectives.py: seismic, metal detector,
area survey, photo, visual inspection and drone scan, plus the gear, kit and specialists an
objective requires before it starts.

Every record is built from the game's schema (ssl_schema.py), so each one carries every field
the editor would save. The shapes are copied from vanilla objectives in initial.cache_block
(read 2026-11-13); none of them has been run on a mod map yet. level_gear_test exists to
prove them one station each.

Plan keys (in a stage, done in any order like the others):

  "seismic": [{"zone", "text", "message", "search": 25, "offset": [10, -5]}]
      makeActionInZone. Vanilla SIDE_SK_01_01_SEISMOVIBRATOR_A: the zone has no props; the
      player gets a search circle `search` m across-radius, its center `offset` m from the
      zone, and vibrates inside it. Pair with "requires": {"addons": ["SEISMIC_VIBRATOR"]}.
  "visit" entries may also take "search" and "offset": a hidden target found with the
      metal detector (vanilla EXP_US_TUTOR_METAL_DETECTOR: visitAllZones, zoneRadius 60).
  "survey": [{"zone", "text", "message", "radius": 40, "cover": 0.7, "offset": [0, 0]}]
      scoutingInfo: drive over `cover` of the circle. A null offset crashes, so one is
      always written.
  "minigame": [{"zone", "text", "photo"|"inspect"|"drone": {...}}]
      minigameInfo; the minigame's settings go on the zone (ZonePropertyMinigame).
        photo:   {"subject": [x, y, z], "from": [x, y, z], "dir": [x, y, z],
                  "focus": [38, 42], "zoom": [28, 35]}
        inspect: {"views": [[[x, y, z], [dx, dy, dz]], ...]}   two or more camera views;
                 the player stops the slider on each
        drone:   {"points": ["zone_a", "zone_b"], "height": 20}   fly the drone over each
                 point zone and hold it in the circle

Objective key:

  "requires": {"addons": ["SEISMIC_VIBRATOR" | "METAL_DETECTOR" | "SIDEBOARD" | ...],
               "kit": {"LED_FLARES": 1}, "specialists": ["MECHANIC"]}
      the deploy screen refuses to start without them. Names are the schema's enum items
      (python ssl_schema.py --enum TruckAddonType | InventoryItemType | Speciality).
"""
from __future__ import annotations

import functools

from ssl_schema import Schema

GEAR_KEYS = ('seismic', 'survey', 'minigame')
GAMES = {'photo': 'MinigameCamera', 'inspect': 'MinigameVisualInspection', 'drone': 'MinigameProcessPoints'}


@functools.lru_cache(maxsize=1)
def schema():
    return Schema()


def rec(type_name, **values):
    return schema().record(type_name, **values)


def vec3(v):
    return rec('Vector3d', x=v[0], y=v[1], z=v[2])


def search_circle(v):
    if 'search' not in v:
        return None
    ox, oy = v.get('offset', (0, 0))
    return rec('ZoneRadiusSettings', zoneRadius=v['search'], forceOffset=True, offsetX=ox, offsetY=oy)


def notification(text, timeout=10):
    if not text:
        return None
    return rec('NotificationBase', textFrames=[text], timeout=timeout)


def visit_zone(v, zone_ref):
    """One TaskSettingVisitZone; `search` hides the zone inside a circle."""
    return rec('TaskSettingVisitZone', globalZoneId=zone_ref, uiDesc=v.get('text', ''),
               notification=notification(v.get('message')), radiusSett=search_circle(v))


def seismic_stage(entries, zone_ref):
    return rec('VisitAllZonesSettings', zones=[visit_zone(v, zone_ref(v['zone'])) for v in entries])


def survey_stage(entries, zone_ref):
    props = []
    for v in entries:
        ox, oy = v.get('offset', (0, 0))
        props.append(rec('ScoutingZoneAreaInfo', zoneGlobalId=zone_ref(v['zone']), uiDesc=v.get('text', ''),
                         notification=notification(v.get('message')), radius=v.get('radius', 40),
                         winCondition=v.get('cover', 0.7),
                         localOffsetScoutingAreaRelativeZone=rec('Vector2d', x=ox, y=oy)))
    return rec('ScoutingSettings', scoutingsProp=props)


def game_kind(v):
    kinds = [k for k in GAMES if k in v]
    if len(kinds) != 1:
        raise ValueError('minigame at %s needs exactly one of %s' % (v.get('zone'), ', '.join(GAMES)))
    return kinds[0]


def game_name(v):
    return '%s_%s' % (v['zone'], game_kind(v))


def minigame_stage(entries, zone_ref):
    return rec('MinigameSettings', minigames=[
        rec('MinigameProperties', zoneGlobalId=zone_ref(v['zone']), name=game_name(v), uiDesc=v.get('text', ''))
        for v in entries])


def minigame_prop(v, zone_ref):
    """ZonePropertyMinigame for the zone a minigame stage names."""
    kind, spec, name = game_kind(v), v[game_kind(v)], game_name(v)
    win = dict(name=name, uiWinHeader=v.get('win', 'Done'), uiWinDesc=v.get('message', ''))
    if kind == 'photo':
        lo_f, hi_f = spec.get('focus', (38, 42))
        lo_z, hi_z = spec.get('zoom', (28, 35))
        game = rec('MinigameCamera', setting=rec(
            'MinigameCameraSetting', positionSubjectForPhoto=vec3(spec['subject']),
            startCameraPosition=vec3(spec['from']), startCameraDir=vec3(spec['dir']),
            minFocusExpected=lo_f, maxFocusExpected=hi_f, minZoomExpected=lo_z, maxZoomExpected=hi_z,
            cameraSubtitle=spec.get('subtitle', 'TEST'), employerTitle=spec.get('title', v['zone'])), **win)
    elif kind == 'inspect':
        views = spec['views']
        points = []
        for i, (pos, look) in enumerate(views):
            wp = rec('ZonePropertyWatchpoint', cameraPosStart=vec3(pos), cameraDirStart=vec3(look))
            if i:                                   # vanilla: every view after the first pans in
                prev = views[i - 1]
                wp.update(cameraPosStart=vec3(prev[0]), cameraDirStart=vec3(prev[1]),
                          cameraPosEnd=vec3(pos), cameraDirEnd=vec3(look),
                          animationTime=4000, startDelayTime=500, finishDelayTime=200)
            points.append(rec('Watchpoint', zonePropertyWatchpoint=wp,
                              substractPosition=schema().enum_index('SubstractPositionEnum', 'CENTER'),
                              substractDifficult=schema().enum_index('SubstractDifficultEnum', 'NORMAL')))
        game = rec('MinigameVisualInspection', setting=rec(
            'MinigameVisualInspectionSetting', watchpoints=points,
            successHeader=win['uiWinHeader'], successBody=win['uiWinDesc']), **win)
    else:
        game = rec('MinigameProcessPoints', zones=[zone_ref(z) for z in spec['points']],
                   height=spec.get('height', 30), heightChangeAllowed=True,
                   uiTooFarHint='Drone is too far', uiSearchDescHint='Search for points to scan',
                   uiTaskDescHint='Hold the drone in the circle', **win)
    return rec('ZonePropertyMinigame', alwaysAvailable=True, setting=game)


def requirements(spec):
    """{field: value} for an objective's `requires`."""
    req = spec.get('requires') or {}
    s = schema()
    return {
        'requiredTruckAddons': [s.enum_index('TruckAddonType', a) for a in req.get('addons', [])],
        'requiredInventory': [rec('InventoryRequirement', type=s.enum_index('InventoryItemType', k), num=n)
                              for k, n in req.get('kit', {}).items()],
        'requiredSpecialities': [s.enum_index('Speciality', p) for p in req.get('specialists', [])],
    }


def problems(name, obj, zone_exists):
    """Plan mistakes these keys can make, as messages."""
    out = []
    req = obj.get('requires') or {}
    for field, enum in (('addons', 'TruckAddonType'), ('specialists', 'Speciality')):
        for item in req.get(field, []):
            if item not in schema().enum_items(enum):
                out.append('%s: %s is not a %s' % (name, item, enum))
    for item in req.get('kit', {}):
        if item not in schema().enum_items('InventoryItemType'):
            out.append('%s: %s is not an InventoryItemType' % (name, item))
    for s in obj.get('stages', []):
        for v in s.get('minigame', []):
            try:
                kind = game_kind(v)
            except ValueError as e:
                out.append('%s: %s' % (name, e))
                continue
            if kind == 'drone':
                out += ['%s: drone point %s is not a zone' % (name, z)
                        for z in v['drone'].get('points', []) if not zone_exists(z)]
            if kind == 'inspect' and len(v['inspect'].get('views', [])) < 2:
                out.append('%s: an inspection needs two or more views' % name)
            if kind == 'photo' and not all(k in v['photo'] for k in ('subject', 'from', 'dir')):
                out.append('%s: a photo needs subject, from and dir' % name)
        for v in s.get('survey', []):
            if not 0 < v.get('cover', 0.7) <= 1:
                out.append('%s: survey cover is a fraction, 0 to 1' % name)
    return out

"""ssl_schema.py -- every field of an engine type, with its default, from the game's own schema.

WHY IT EXISTS. The map editor reads objective_settings.json and zone_settings.json as full
records: every field of a type, enums as their index, `$type` on every object. Saber's guide
documents about half the types. The editor ships the whole schema next to its exe,
`Sources/BinEditor/meta_desc_ssl.ps`, so a record built from it is exactly what the editor
itself would save, for types nobody has written down (scouting, minigames, seismic stages).

    from ssl_schema import Schema
    s = Schema()                         # finds the file through gamepaths, or SABER_SCHEMA
    s.record('MinigameCameraSetting')    # {'$type': 'MinigameCameraSetting', 'cameraSubtitle': ..}
    s.enum_index('TruckAddonType', 'METAL_DETECTOR')   # 1
    s.members('ScoutingSettings')        # field -> raw schema entry

    python ssl_schema.py <Type>          print one type's default record
    python ssl_schema.py --enum <Enum>   print an enum's items with their index

Rules, read from records the editor wrote (build_objectives.py, proven in game):
enums are saved as their index, a nullable pointer as null, arrays and dicts empty, and a
subtype keeps its parent's fields.
"""
from __future__ import annotations

import json
import os
import re
import sys

DEFAULT_PATHS = []          # set SABER_SCHEMA to the path of meta_desc_ssl.ps if the game is not found
SCALAR = {'string': '', 'int': 0, 'float': 0, 'bool': False, 'uint': 0, 'double': 0}
TOKEN = re.compile(r'\s*(?:(?P<str>"(?:[^"\\]|\\.)*")|(?P<punct>[{}\[\]=,])|(?P<word>[^\s{}\[\]=,"]+))')


def _tokens(text):
    pos = 0
    n = len(text)
    while pos < n:
        m = TOKEN.match(text, pos)
        if not m:
            if text[pos:].strip() == '':
                return
            raise ValueError('schema parse error near %r' % text[pos:pos + 40])
        pos = m.end()
        if m.group('str') is not None:
            yield ('s', json.loads(m.group('str')))
        elif m.group('punct'):
            yield ('p', m.group('punct'))
        elif m.group('word'):
            yield ('w', m.group('word'))


def _word(w):
    if w == 'True':
        return True
    if w == 'False':
        return False
    try:
        return int(w)
    except ValueError:
        pass
    try:
        return float(w)
    except ValueError:
        return w


class _Parser:
    def __init__(self, text):
        self.t = list(_tokens(text))
        self.i = 0

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else (None, None)

    def take(self):
        tok = self.t[self.i]
        self.i += 1
        return tok

    def value(self):
        kind, v = self.take()
        if kind == 's':
            return v
        if kind == 'w':
            return _word(v)
        if v == '{':
            return self.obj('}')
        if v == '[':
            out = []
            while self.peek() != ('p', ']'):
                out.append(self.value())
                if self.peek() == ('p', ','):
                    self.take()
            self.take()
            return out
        raise ValueError('unexpected %r' % v)

    def obj(self, end):
        out = {}
        while self.i < len(self.t) and self.peek() != ('p', end):
            _, key = self.take()
            eq = self.take()
            if eq != ('p', '='):
                raise ValueError('expected = after %r' % key)
            out[key] = self.value()
        if end:
            self.take()
        return out


def find_schema():
    env = os.environ.get('SABER_SCHEMA')
    if env:
        return env
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from saber import gamepaths          # noqa: E402
        p = os.path.join(gamepaths.game_dir('expeditions'), 'Sources', 'BinEditor', 'meta_desc_ssl.ps')
        if os.path.isfile(p):
            return p
    except Exception:
        pass
    for p in DEFAULT_PATHS:
        if os.path.isfile(p):
            return p
    raise FileNotFoundError('meta_desc_ssl.ps not found; set SABER_SCHEMA to its path')


class Schema:
    def __init__(self, path=None):
        with open(path or find_schema(), encoding='utf-8', errors='replace') as f:
            self.types = _Parser(f.read()).obj(None)

    def enum_items(self, name):
        t = self.types[name]
        if t.get('__type') != 'enum':
            raise KeyError('%s is not an enum' % name)
        return t['__items']

    def enum_index(self, name, item):
        return self.enum_items(name).index(item)

    def members(self, name):
        """Own fields plus every parent's, parent first, as the editor writes them."""
        t = self.types[name]
        parent = t.get('__type')
        out = {}
        if parent and parent not in ('object', 'enum') and parent in self.types:
            out.update(self.members(parent))
        out.update(t.get('__members', {}))
        return out

    def field_default(self, entry):
        kind = entry.get('__type')
        if kind == 'mod':                       # pointer: null unless filled in
            return None
        if kind == 'array':
            return []
        if kind == 'dict':
            return {}
        if kind == 'collection':                # dict<Base>: the editor saves {}
            return {} if entry.get('__typeEngine', '').startswith('dict') else []
        if kind in SCALAR:
            return entry.get('__defaultValue', SCALAR[kind])
        target = self.types.get(kind)
        if target is not None and target.get('__type') == 'enum':
            d = entry.get('__defaultValue', target.get('__defaultValue', target['__items'][0]))
            return target['__items'].index(d) if isinstance(d, str) else d
        if target is not None:
            return self.record(kind)
        return entry.get('__defaultValue')

    def record(self, type_name, /, **values):
        """A full record of `type_name` with its defaults; keyword arguments override fields."""
        rec = {'$type': type_name}
        for field, entry in sorted(self.members(type_name).items()):
            rec[field] = self.field_default(entry)
        unknown = set(values) - set(rec)
        if unknown:
            raise KeyError('%s has no field %s' % (type_name, ', '.join(sorted(unknown))))
        rec.update(values)
        return rec


def main(argv):
    if not argv or argv[0] in ('-h', '--help'):
        print(__doc__)
        return 0
    s = Schema()
    if argv[0] == '--enum':
        for i, item in enumerate(s.enum_items(argv[1])):
            print(i, item)
        return 0
    print(json.dumps(s.record(argv[0]), indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

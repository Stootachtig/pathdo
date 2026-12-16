"""Build the Path-Doer rules library from the Foundry VTT PF2e dataset (Remaster entries only)."""
import json, glob, re, html, os, sys, collections

SRC = sys.argv[1] if len(sys.argv) > 1 else 'pf2/packs/pf2e'
OUT = sys.argv[2] if len(sys.argv) > 2 else 'public/lib'
REPO = os.path.abspath(os.path.join(SRC, '..', '..'))
os.makedirs(OUT, exist_ok=True)

def load(pack):
    out = []
    for f in glob.glob(f'{SRC}/{pack}/**/*.json', recursive=True):
        if f.endswith('_folders.json'):
            continue
        d = json.load(open(f))
        if isinstance(d, dict):
            out.append(d)
    return out

def remaster(d):
    p = d.get('system', {}).get('publication') or {}
    return p.get('remaster') is True

# ---------- text cleaning ----------
GLYPH = {'1': '◆', 'a': '◆', '2': '◆◆', 'd': '◆◆', '3': '◆◆◆', 't': '◆◆◆', 'r': '⟲', 'f': '◇', 'free': '◇', 'reaction': '⟲'}
SAVE = {'fortitude': 'Fortitude', 'reflex': 'Reflex', 'will': 'Will'}

def check_repl(m):
    params, label = m.group(1), m.group(2)
    if label:
        return label
    parts = params.split('|')
    typ = parts[0].split(':', 1)[1] if parts[0].startswith('type:') else parts[0]
    dc = basic = None
    for p in parts[1:]:
        if p.startswith('dc:'):
            v = p[3:]
            dc = v if re.fullmatch(r'\d+', v) else None
        if p == 'basic' or p == 'basic:true':
            basic = True
    name = SAVE.get(typ, typ.replace('-', ' ').title())
    txt = (f'DC {dc} ' if dc else '') + ('basic ' if basic else '') + name
    txt += ' save' if typ in SAVE else ' check'
    return txt

SCAL = {'ceil(@actor.level/2)': 'half your level, rounded up', 'floor(@actor.level/2)': 'half your level', '@actor.level': 'your level',
        'floor(@actor.level/4)': 'a quarter of your level', 'floor(@actor.level/3)': 'a third of your level', '@item.level': 'the spell rank', '@item.rank': 'the spell rank',
        'floor(@item.level/2)': 'half the rank', 'ceil(@item.level/2)': 'half the rank, rounded up', '2*floor(@actor.level/2)': 'your level (rounded down to even)'}
def scal(x):
    x = x.replace(' ', '')
    while x.startswith('(') and x.endswith(')') and x.count('(') == x.count(')'):
        inner = x[1:-1]
        depth = 0; ok = True
        for ch in inner:
            depth += ch == '('; depth -= ch == ')'
            if depth < 0: ok = False; break
        if not ok: break
        x = inner
    return SCAL.get(x)

def dmg_repl(m):
    label = m.group(2)
    if label:
        return label
    f = m.group(1).split('|')[0]
    parts = []
    terms, depth, cur = [], 0, ''
    for ch in f:
        if ch in '([': depth += 1
        if ch in ')]': depth -= 1
        if ch == ',' and depth == 0: terms.append(cur); cur = ''
        else: cur += ch
    terms.append(cur)
    for term in terms:
        types = ' '.join(t.replace(',', ' ') for t in re.findall(r'\[([a-z,\-]+)\]', term))
        body = re.sub(r'\[[^\]]*\]', '', term).strip()
        note = ''
        def dice(mm):
            nonlocal note
            mult, die = mm.group(1), mm.group(2)
            if '@' in mult:
                w = scal(mult)
                if not w: return '?'
                note = f' (X = {w})'
                return f'Xd{die}'
            return mult.strip('()') + 'd' + die
        body = re.sub(r'(\((?:[^()]|\([^()]*\))*\)|\d+)d(\d+)', dice, body)
        body = re.sub(r'\+?\s*\(?(@[\w.]+|(?:ceil|floor)\(@[^)]*\))\)?', lambda mm: ('+' if mm.group(0).lstrip().startswith('+') else '') + (scal(mm.group(1)) or '?'), body)
        if '?' in body or '@' in body or 'max(' in body or 'min(' in body:
            parts.append(('damage that scales with level' + (' (' + types + ')' if types else '')))
            continue
        body = body.replace('(', '').replace(')', '').replace('{', '').replace('}', '')
        parts.append(re.sub(r'\s+', ' ', (body + ' ' + types).strip()) + note)
    return ' plus '.join(parts)

def tmpl_repl(m):
    if m.group(2):
        return m.group(2)
    p = dict(x.split(':', 1) if ':' in x else ('type', x) for x in m.group(1).split('|'))
    return f"{p.get('distance', '')}-foot {p.get('type', '')}".strip('-')

# Shared texts that features point to with @Localize[...] live in the dataset's language files.
LANG = {}
for _fn in ('en.json', 're-en.json'):
    _p = os.path.join(SRC, '..', '..', 'static', 'lang', _fn)
    if os.path.exists(_p):
        def _flat(x, pre=''):
            if isinstance(x, dict):
                for k, v in x.items():
                    _flat(v, pre + '.' + k if pre else k)
            elif isinstance(x, str):
                LANG[pre] = x
        _flat(json.load(open(_p, encoding='utf-8')))

def localize(t, depth=0):
    if depth > 3 or '@Localize' not in t:
        return t
    return localize(re.sub(r'@Localize\[([^\]]+)\]', lambda m: LANG.get(m.group(1), ''), t), depth + 1)

def clean(h, fxnames=None):
    if not h:
        return ''
    t = localize(h)
    # effect links get their own paragraph in Foundry; note them and drop them
    def uuid_repl(m):
        target, label = m.group(1), m.group(2)
        name = target.rsplit('.', 1)[-1]
        if 'spell-effects' in target or 'equipment-effects' in target or 'feat-effects' in target or 'other-effects' in target:
            if fxnames is not None:
                fxnames.append(name)
            return ''
        if label:
            return label
        if re.fullmatch(r'[A-Za-z0-9]{16}', name):
            return ''
        return name
    t = re.sub(r'@UUID\[([^\]]+)\](?:\{([^}]*)\})?', uuid_repl, t)
    t = re.sub(r'@Check\[([^\]]+)\](?:\{([^}]*)\})?', check_repl, t)
    t = re.sub(r'@Damage\[((?:[^\[\]]|\[[^\]]*\])*)\](?:\{([^}]*)\})?', dmg_repl, t)
    t = re.sub(r'@Template\[([^\]]+)\](?:\{([^}]*)\})?', tmpl_repl, t)
    t = re.sub(r'\[\[/(?:gm|b)?r\s*([^\]]*?)\]\](?:\{([^}]*)\})?', lambda m: m.group(2) or re.sub(r'#.*', '', m.group(1)).replace('{', '').replace('}', '').strip(), t)
    t = re.sub(r'\[\[/act\s+([\w-]+)[^\]]*\]\](?:\{([^}]*)\})?', lambda m: m.group(2) or m.group(1).replace('-', ' ').title(), t)
    t = re.sub(r'\s*\([^()]*@actor[^()]*(?:\([^()]*\)[^()]*)*\)', '', t)
    t = re.sub(r'@(Localize|Embed|Compendium)\[[^\]]*\](?:\{[^}]*\})?', '', t)
    t = re.sub(r'<span class="action-glyph">\s*([^<]+?)\s*</span>', lambda m: GLYPH.get(m.group(1).strip().lower(), ''), t)
    # html -> mini markup
    t = re.sub(r'(?is)<(h[1-6])[^>]*>(.*?)</\1>', lambda m: '\n\n**' + re.sub('<[^>]+>', '', m.group(2)).strip() + '**\n\n', t)
    t = re.sub(r'(?is)<(strong|b)>\s*(.*?)\s*</\1>', lambda m: '**' + re.sub('<[^>]+>', '', m.group(2)) + '** ', t)
    t = re.sub(r'(?i)<hr\s*/?>', '\n\n---\n\n', t)
    t = re.sub(r'(?i)<br\s*/?>', '\n', t)
    t = re.sub(r'(?i)<li[^>]*>', '\n• ', t)
    t = re.sub(r'(?i)</(p|div|ul|ol|li|table|tr|section|blockquote)>', '\n\n', t)
    t = re.sub(r'(?i)</t[dh]>', ' | ', t)
    t = re.sub(r'<[^>]+>', '', t)
    t = html.unescape(t)
    t = re.sub(r'\*\*\s*\*\*', '', t)
    t = re.sub(r'\b(save|check) (\1s?)\b', r'\2', t)
    t = re.sub(r' \| *\n', '\n', t)
    t = re.sub(r'[ \t]+', ' ', t)
    t = re.sub(r' *\n *', '\n', t)
    t = re.sub(r'\n{3,}', '\n\n', t)
    t = re.sub(r'(\n\n---)+\s*$', '', t.strip())
    t = re.sub(r'^\s*---\n\n', '', t)
    t = re.sub(r'\n• \n', '\n', t)
    return t.strip()

def action_code(sys_):
    at = (sys_.get('actionType') or {}).get('value')
    av = (sys_.get('actions') or {}).get('value')
    if at == 'reaction': return 'r'
    if at == 'free': return 'f'
    if at == 'action' and av: return str(av)
    return ''

def spell_time(v):
    v = (v or '').strip().lower()
    m = {'1': '1', '2': '2', '3': '3', 'reaction': 'r', 'free': 'f', '1 to 3': '1-3', '1 or 2': '1-2', '2 or 3': '2-3', '1 - 3': '1-3'}
    return m.get(v, v)

def price(p):
    v = (p or {}).get('value') or {}
    out = []
    for k in ['pp', 'gp', 'sp', 'cp']:
        if v.get(k):
            out.append(f"{v[k]:,} {k}")
    return ' '.join(out)

def bulk(b):
    v = (b or {}).get('value', 0)
    if v == 0.1: return 'L'
    if not v: return ''
    return str(int(v)) if float(v).is_integer() else str(v)

ids = collections.Counter()
def mkid(prefix):
    ids[prefix] += 1
    return prefix + format(ids[prefix], 'x')

SOURCES = collections.Counter()
def base(d, kind, prefix):
    s = d['system']
    tr = s.get('traits') or {}
    e = {'i': mkid(prefix), 'n': d['name'], 'k': kind}
    lv = (s.get('level') or {}).get('value')
    if lv is not None:
        e['l'] = lv
    if tr.get('rarity') and tr['rarity'] != 'common':
        e['r'] = tr['rarity']
    if tr.get('value'):
        e['tr'] = tr['value']
    pub = (s.get('publication') or {}).get('title', '')
    if pub:
        e['s'] = pub
        SOURCES[pub] += 1
    return e

def add_meta(e, pairs):
    m = [[k, str(v)] for k, v in pairs if v not in (None, '', 0, [], False)]
    if m:
        e['m'] = m

# ---------- effects (for "Apply effect") ----------
SEL = {'attack': 'atk', 'attack-roll': 'atk', 'strike-attack-roll': 'atk', 'damage': 'dmg', 'strike-damage': 'dmg', 'ac': 'ac',
       'saving-throw': 'save', 'fortitude': 'fort', 'reflex': 'ref', 'will': 'will', 'perception': 'per', 'skill-check': 'skill', 'all': 'check'}
SKILLS = ['acrobatics', 'arcana', 'athletics', 'crafting', 'deception', 'diplomacy', 'intimidation', 'medicine', 'nature', 'occultism', 'performance', 'religion', 'society', 'stealth', 'survival', 'thievery']
TY = {'status': 's', 'circumstance': 'c', 'item': 'i'}

def tiers(v):
    """number -> [[0,n]]; ternary(gte(@item.level,N),A,rest) -> [[N,A],...,[0,base]]"""
    if isinstance(v, (int, float)):
        return [[0, int(v)]]
    v = str(v).replace(' ', '')
    out = []
    while True:
        m = re.fullmatch(r'ternary\(gte\(@item\.level,(\d+)\),(-?\d+),(.*)\)', v)
        if not m:
            break
        out.append([int(m.group(1)), int(m.group(2))])
        v = m.group(3)
    if re.fullmatch(r'-?\d+', v):
        out.append([0, int(v)])
        return out
    return None

def effect_of(d):
    mods = []
    for r in d['system'].get('rules', []):
        if r.get('key') != 'FlatModifier' or r.get('predicate'):
            continue
        t = TY.get(r.get('type'))
        tv = tiers(r.get('value'))
        if not t or not tv:
            continue
        sel = r.get('selector')
        tg = []
        for x in (sel if isinstance(sel, list) else [sel]):
            if x in SEL: tg.append(SEL[x])
            elif x in SKILLS: tg.append('sk:' + x)
        if tg:
            mods.append({'type': t, 'tg': sorted(set(tg)), 'v': tv})
    if not mods:
        return None
    du = d['system'].get('duration') or {}
    dur = str(du.get('value')) if du.get('unit') == 'rounds' and du.get('value') else 'fight'
    return {'mods': mods, 'dur': dur}

effects = {}
for d in load('spell-effects'):
    fx = effect_of(d)
    if fx:
        effects[d['name']] = fx

# ---------- spells ----------
lib = collections.defaultdict(list)
SPELL_ID = {}  # Foundry id and name -> library id, for "this feat gives you these spells"
for d in load('spells'):
    if not remaster(d): continue
    s = d['system']; trv = (s.get('traits') or {}).get('value') or []
    e = base(d, 'spell', 's')
    SPELL_ID[d.get('_id', '')] = e['i']; SPELL_ID[d['name'].lower()] = e['i']
    fxn = []
    e['d'] = clean(s['description']['value'], fxn)
    e['a'] = spell_time((s.get('time') or {}).get('value'))
    e['c'] = 'focus' if 'focus' in trv else 'cantrip' if 'cantrip' in trv else 'ritual' if s.get('ritual') else 'spell'
    trad = (s.get('traits') or {}).get('traditions') or []
    if trad: e['tt'] = trad
    area = s.get('area') or {}
    df = (s.get('defense') or {})
    sv = (df.get('save') or {})
    defense = (('basic ' if sv.get('basic') else '') + SAVE.get(sv.get('statistic'), '')) if sv.get('statistic') else ((df.get('passive') or {}).get('statistic') or '').upper() if df.get('passive') else ''
    dur = (s.get('duration') or {})
    add_meta(e, [('Traditions', ', '.join(t.title() for t in trad)), ('Cast', '' if e['a'] in ('1', '2', '3', 'r', 'f', '1-3', '1-2', '2-3') else (s.get('time') or {}).get('value')),
                 ('Range', (s.get('range') or {}).get('value')), ('Area', f"{area.get('value')}-foot {area.get('type')}" if area.get('value') else ''),
                 ('Targets', (s.get('target') or {}).get('value')), ('Defense', defense),
                 ('Duration', ('sustained, up to ' if dur.get('sustained') else '') + (dur.get('value') or '') if (dur.get('value') or dur.get('sustained')) else ''),
                 ('Requirements', s.get('requirements')), ('Cost', (s.get('cost') or {}).get('value'))])
    for n in fxn:
        if n in effects:
            e['fx'] = effects[n]; break
    lib['spells'].append(e)

# ---------- what a feat or option gives in spells ----------
NUMW = {'a': 1, 'an': 1, 'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5}
TRADS = ('arcane', 'divine', 'occult', 'primal')
ATTRW = {'strength': 'str', 'dexterity': 'dex', 'constitution': 'con', 'intelligence': 'int', 'wisdom': 'wis', 'charisma': 'cha'}
def grants(name, html, text):
    t = text
    g = {}
    m = re.match(r'(Basic|Expert|Master) (.+?) Spellcasting$', name)
    if m and re.search(r'Spellcasting Feat benefits|Spellcasting Benefits', t, re.I):
        g['arch'] = {'step': m.group(1).lower(), 'of': m.group(2)}
    m = re.search(r'cast spells like an? (\w+)', t, re.I)
    if m and name.endswith('Dedication'):
        tr = re.search(r'they are (\w+) [\w ]*?spells', t)
        at = re.search(r'key spellcasting attribute for [\w ]+? is (\w+)', t, re.I)
        g['arch'] = {'step': 'dedication', 'of': name[:-len(' Dedication')],
                     'trad': tr.group(1).lower() if tr and tr.group(1).lower() in TRADS else '',
                     'attr': ATTRW.get((at.group(1) if at else '').lower(), '')}
    if re.search(r'innate (spell|cantrip)', t, re.I): g['innate'] = 1
    if re.search(r'focus spell|focus pool|focus point', t, re.I): g['focus'] = 1
    if re.search(r'(to|in) your (spell )?(repertoire|spellbook)|your familiar (knows|learns)', t, re.I) and 'arch' not in g: g['list'] = 1
    if not g: return None
    ids = []
    for m in re.finditer(r'@UUID\[Compendium\.pf2e\.spells-srd\.Item\.([^\]]+)\]', html or ''):
        k = m.group(1); sid = SPELL_ID.get(k) or SPELL_ID.get(k.lower())
        if sid and sid not in ids: ids.append(sid)
    if ids: g['sp'] = ids[:12]
    m = re.search(r'\b(a|an|one|two|three|four|five|\d)\s+(common\s+)?(\w+\s+)?(cantrips?)\b', t, re.I) or \
        re.search(r'\b(?:choose|select|learn|pick|add)\s+(a|an|one|two|three|four|five|\d)\s+(common\s+)?(\w+\s+)?(spells?)\b(?!\s*(slot|attack|DC|rank))', t, re.I)
    if m and (g.get('arch') or {}).get('step', 'dedication') != 'dedication': m = None
    if m:
        m = type('M', (), {'group': lambda self, i, _m=m: _m.group(i - 1) if i > 1 else ''})()
        n = NUMW.get(m.group(2).lower()) or int(m.group(2)) if m.group(2).isdigit() or m.group(2).lower() in NUMW else 1
        tr = (m.group(4) or '').strip().lower()
        if tr not in TRADS:
            tm = re.search(r'from the (arcane|divine|occult|primal) (spell )?list', t, re.I) or re.search(r'(arcane|divine|occult|primal) (innate )?(spell|cantrip)', t, re.I)
            tr = tm.group(1).lower() if tm else ''
        g['pick'] = {'n': min(n, 5), 'c': 'cantrip' if m.group(5).lower().startswith('cantrip') else 'spell', 'tt': tr}
    if g.get('innate'):
        g['per'] = 'will' if re.search(r'at will', t, re.I) and not re.search(r'once per day|1/day', t, re.I) else 'day'
    return g

# ---------- feats ----------
for d in load('feats'):
    if not remaster(d): continue
    s = d['system']
    e = base(d, 'feat', 'f')
    e['c'] = s.get('category') or ''
    e['a'] = action_code(s)
    e['d'] = clean(s['description']['value'])
    gs = grants(d['name'], s['description']['value'], e['d'])
    if gs: e['gs'] = gs
    pre = '; '.join(p.get('value', '') for p in ((s.get('prerequisites') or {}).get('value') or []) if p.get('value'))
    add_meta(e, [('Prerequisites', pre), ('Frequency', ((s.get('frequency') or {}).get('per') and f"{(s.get('frequency') or {}).get('max', 1)} per {(s.get('frequency') or {}).get('per')}")),
                 ('Trigger', clean((s.get('trigger') or {}).get('value') if isinstance(s.get('trigger'), dict) else s.get('trigger') or '')),
                 ('Requirements', clean((s.get('requirements') or {}).get('value') if isinstance(s.get('requirements'), dict) else s.get('requirements') or ''))])
    lib['feats'].append(e)

# ---------- items ----------
ITYPE = {'weapon': 'Weapon', 'armor': 'Armor', 'shield': 'Shield', 'consumable': 'Consumable', 'equipment': 'Gear', 'backpack': 'Container', 'treasure': 'Treasure', 'ammo': 'Ammunition', 'kit': 'Kit'}
for d in load('equipment'):
    if not remaster(d): continue
    s = d['system']; t = d['type']
    e = base(d, 'item', 'i')
    e['c'] = ITYPE.get(t, t.title())
    if t == 'consumable' and s.get('category'):
        e['c2'] = s['category']
    e['d'] = clean(s['description']['value'])
    e['b'] = bulk(s.get('bulk'))
    usage = ((s.get('usage') or {}).get('value') or '').replace('-', ' ')
    meta = [('Price', price(s.get('price'))), ('Bulk', e['b']), ('Usage', usage if usage != 'other' else '')]
    if t == 'weapon':
        dm = s.get('damage') or {}
        e['w'] = {'die': dm.get('die') or 'd4', 'dice': dm.get('dice') or 1, 'dt': dm.get('damageType') or '', 'cat': s.get('category') or 'simple', 'range': s.get('range') or 0}
        rl = (s.get('reload') or {}).get('value')
        if s.get('range') and rl not in (None, '', '-'):
            e['w']['rl'] = rl  # reload: '0', '1', '2' … (Interact actions)
        mu = s.get('meleeUsage')
        if mu:  # combination weapons: the melee half
            md = mu.get('damage') or {}
            e['w']['mu'] = {'die': md.get('die') or 'd4', 'dt': md.get('type') or md.get('damageType') or '', 'group': mu.get('group') or '', 'tr': mu.get('traits') or []}
        meta += [('Damage', f"{dm.get('dice', 1)}{dm.get('die', '')} {dm.get('damageType', '')}".strip() if dm.get('die') else ''), ('Category', (s.get('category') or '').title()), ('Group', (s.get('group') or '').title()),
                 ('Range', f"{s['range']} ft" if s.get('range') else ''), ('Reload', (s.get('reload') or {}).get('value') if s.get('range') else '')]
    if t == 'armor':
        e['ar'] = {'ac': s.get('acBonus', 0), 'dex': s.get('dexCap', 99) if s.get('dexCap') is not None else 99, 'check': s.get('checkPenalty', 0) or 0, 'spd': s.get('speedPenalty', 0) or 0, 'str': s.get('strength', 0) or 0, 'cat': s.get('category') or 'light'}
        meta += [('AC bonus', f"+{s.get('acBonus', 0)}"), ('Dex cap', s.get('dexCap')), ('Check penalty', s.get('checkPenalty')), ('Speed penalty', f"{s.get('speedPenalty')} ft" if s.get('speedPenalty') else ''),
                 ('Strength', f"+{s['strength']}" if s.get('strength') else ''), ('Category', (s.get('category') or '').title())]
    if t == 'shield':
        hp = s.get('hp') or {}
        meta += [('AC bonus', f"+{s.get('acBonus', 0)}"), ('Hardness', s.get('hardness')), ('HP', hp.get('max')), ('Broken threshold', hp.get('brokenThreshold') or (hp.get('max', 0) // 2 if hp.get('max') else ''))]
        e['sh'] = [s.get('acBonus', 2), s.get('hardness', 0), hp.get('max', 0), hp.get('brokenThreshold') or hp.get('max', 0) // 2]
    if t == 'ammo':
        nm = d['name']
        basic = (s.get('level') or {}).get('value', 0) == 0 and (nm in ('Arrows', 'Bolts', 'Sling Bullets', 'Blowgun Darts', 'Backpack Ballista Bolts') or nm.startswith('Rounds') or 'Magazine' in nm)
        e['am'] = {'n': s.get('quantity') or 1, 'basic': 1 if basic else 0}
        u = s.get('uses') or {}
        if (u.get('max') or 1) > 1: e['am']['shots'] = u['max']
    if t == 'backpack':
        bk = s.get('bulk') or {}
        meta += [('Capacity', f"{bk.get('capacity')} Bulk" if bk.get('capacity') else ''), ('Bulk ignored', bk.get('ignored'))]
    add_meta(e, meta)
    lib['items'].append(e)

# ---------- actions ----------
for d in load('actions'):
    if not remaster(d): continue
    s = d['system']
    e = base(d, 'action', 'a')
    e['a'] = action_code(s)
    e['c'] = s.get('category') or ''
    e['d'] = clean(s['description']['value'])
    lib['actions'].append(e)

# ---------- conditions ----------
for d in load('conditions'):
    s = d['system']
    e = base(d, 'condition', 'c')
    e.pop('l', None)
    e['d'] = clean(s['description']['value'])
    lib['conditions'].append(e)

# ---------- character options ----------
for pack, kind, pre in [('ancestries', 'ancestry', 'an'), ('heritages', 'heritage', 'he'), ('backgrounds', 'background', 'bg'), ('class-features', 'feature', 'cf'), ('classes', 'class', 'cl')]:
    for d in load(pack):
        if not remaster(d): continue
        s = d['system']
        e = base(d, kind, pre)
        e['d'] = clean(s['description']['value'])
        e['a'] = action_code(s)
        if kind in ('heritage', 'background', 'feature'):
            gs = grants(d['name'], s['description']['value'], e['d'])
            if gs: e['gs'] = gs
        def boosts(x):
            return [sorted(v.get('value') or []) for k, v in sorted((x or {}).items()) if (v.get('value') or [])]
        if kind == 'ancestry':
            e['anc'] = {'hp': s.get('hp'), 'speed': s.get('speed'), 'size': s.get('size'), 'b': boosts(s.get('boosts')), 'f': [x for v in (s.get('flaws') or {}).values() for x in (v.get('value') or [])],
                        'lang': (s.get('languages') or {}).get('value') or [], 'addl': (s.get('additionalLanguages') or {}).get('count') or 0}
            add_meta(e, [('Hit Points', s.get('hp')), ('Size', ', '.join(s.get('size', [])) if isinstance(s.get('size'), list) else s.get('size')), ('Speed', f"{s.get('speed')} ft" if s.get('speed') else '')])
        if kind == 'class':
            add_meta(e, [('Hit Points', f"{s.get('hp')} + Con per level" if s.get('hp') else '')])
            lv = lambda k: (s.get(k) or {}).get('value') or []
            ts = s.get('trainedSkills') or {}
            e['start'] = {'att': s.get('attacks') or {}, 'def': s.get('defenses') or {}, 'sav': s.get('savingThrows') or {}, 'per': s.get('perception') or 0,
                          'sk': ts.get('value') or [], 'add': ts.get('additional') or 0, 'cast': s.get('spellcasting') or 0}
            e['start']['att'] = {k: v for k, v in e['start']['att'].items() if isinstance(v, int)}
            e['prog'] = {'hp': s.get('hp'), 'key': (s.get('keyAbility') or {}).get('value') or [],
                         'anc': lv('ancestryFeatLevels'), 'cls': lv('classFeatLevels'), 'gen': lv('generalFeatLevels'),
                         'skf': lv('skillFeatLevels'), 'ski': lv('skillIncreaseLevels'),
                         'ft': sorted([[it.get('level', 1), it.get('name', '')] for it in (s.get('items') or {}).values() if it.get('name')])}
        if kind == 'heritage':
            e['her'] = (s.get('ancestry') or {}).get('name') or '*'
            if (s.get('ancestry') or {}).get('name'):
                add_meta(e, [('Ancestry', s['ancestry']['name'])])
        if kind == 'background':
            ts = s.get('trainedSkills') or {}
            e['bg'] = {'b': boosts(s.get('boosts')), 'sk': ts.get('value') or [], 'lore': ts.get('lore') or [], 'feat': [it.get('name') for it in (s.get('items') or {}).values() if it.get('name')]}
        lib['options'].append(e)

for k, v in lib.items():
    for e in v:
        for key in [x for x in e if e[x] in ('', None, [])]:
            del e[key]
    v.sort(key=lambda e: e['n'])
    json.dump(v, open(f'{OUT}/{k}.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    print(k, len(v), round(os.path.getsize(f'{OUT}/{k}.json') / 1e6, 2), 'MB')
json.dump({'sources': sorted(SOURCES), 'built': os.popen(f'git -C "{REPO}" log -1 --format=%cs').read().strip()}, open(f'{OUT}/about.json', 'w'), ensure_ascii=False)
print('effects linked:', sum(1 for e in lib['spells'] if 'fx' in e))

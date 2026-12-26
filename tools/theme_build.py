"""Build the Daylight Salon (light) override stylesheet for one CSP page.

Prototype generator. Reads the page's dark CSS (never edits it) and emits a
scoped stylesheet ``html[data-theme="light"] ...`` that restates only the
colour-bearing declarations with Daylight colour equivalents. Dark mode keeps
using the original stylesheet untouched.
"""
from __future__ import annotations
import colorsys, re, sys, os, json

# --------------------------------------------------------------------------- colour utils
def _lin(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

def lum(rgb):
    r, g, b = rgb
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)

def srgb_from_y(y):
    y = max(0.0, min(1.0, y))
    c = y * 12.92 if y <= 0.0031308 else 1.055 * (y ** (1 / 2.4)) - 0.055
    return max(0, min(255, int(round(c * 255))))

def hls(rgb):
    r, g, b = [v / 255.0 for v in rgb]
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    return h * 360.0, l, s

def rgb_from_hls(h, l, s):
    r, g, b = colorsys.hls_to_rgb((h % 360.0) / 360.0, max(0, min(1, l)), max(0, min(1, s)))
    return (int(round(r * 255)), int(round(g * 255)), int(round(b * 255)))

def clamp(v, lo, hi):
    return max(lo, min(hi, v))

def rgb_to_hex(rgb):
    return '#%02x%02x%02x' % rgb

def rgba(rgb, a):
    if a >= 0.999:
        return rgb_to_hex(rgb)
    return 'rgba(%d, %d, %d, %.3f)' % (rgb[0], rgb[1], rgb[2], clamp(a, 0, 1))

# --------------------------------------------------------------------------- palette targets
INK_DEEP = (31, 39, 51)          # primary graphite-indigo
BRONZE = (112, 80, 28)           # accent text on ivory
BRONZE_MUTED = (106, 82, 48)
AMBER = (126, 80, 12)            # warning / amber ink
ROSE = (144, 40, 57)
GREEN = (26, 99, 74)
BLUE = (28, 88, 128)
VIOLET = (93, 61, 156)
TEAL = (24, 100, 112)
INK_RGB = (33, 43, 58)           # translucent ink overlays on light surfaces
SHADOW_RGB = (58, 49, 38)        # warm umber-tinted shadow

# --------------------------------------------------------------------------- classification
def family(rgb):
    r, g, b = rgb
    mx, mn = max(rgb), min(rgb)
    chroma = (mx - mn) / mx if mx else 0.0
    h, l, s = hls(rgb)
    if chroma < 0.17:
        # near-neutral: red/green hints still count as semantic when clear
        if r - g >= 14 and abs(g - b) <= 9:
            return 'rose'
        if g - r >= 10 and g - b >= 4:
            return 'green'
        return 'neutral'
    if 14 <= h <= 68:
        if s > 0.66 and 30 <= h <= 44 and (r - g) >= 20 and (g - b) >= 40:
            return 'amber'
        return 'gold'
    if 68 < h <= 185:
        if s < 0.26:
            return 'neutral'
        if h >= 165:
            return 'teal'
        return 'green'
    if 185 < h <= 258:
        # steel-grey UI text is neutral, not semantic blue
        if s < 0.31:
            return 'neutral'
        return 'blue'
    if 258 < h <= 325:
        return 'violet'
    return 'rose'

def is_warm_light(rgb):
    r, g, b = rgb
    return min(rgb) >= 190 and r >= g - 4 and g >= b - 4 and (r - b) >= 6

def fg_colour(rgb, alpha=1.0):
    """Map a dark-theme foreground (text / icon / stroke) to Daylight ink."""
    y = lum(rgb)
    if y < 0.115:
        return rgb, alpha
    fam = family(rgb)
    if fam == 'neutral':
        yt = 0.014 + (1.0 - min(1.0, y)) ** 2 * 0.145
        yt = min(yt, 0.122)
        g = srgb_from_y(yt)
        if rgb[0] >= rgb[2] + 3:          # warm graphite
            out = (min(255, int(round(g * 1.06))), int(round(g * 0.99)), int(round(g * 0.90)))
        else:                              # indigo / slate
            out = (int(round(g * 0.945)), int(round(g * 0.99)), min(255, int(round(g * 1.055))))
        return out, alpha
    if fam == 'amber':
        return AMBER, alpha
    if fam == 'gold':
        return (BRONZE if y >= 0.25 else BRONZE_MUTED), alpha
    if fam == 'rose':
        return ROSE, alpha
    if fam == 'green':
        return GREEN, alpha
    if fam == 'teal':
        return TEAL, alpha
    if fam == 'blue':
        return BLUE, alpha
    if fam == 'violet':
        return VIOLET, alpha
    return INK_DEEP, alpha

def surface_colour(rgb, alpha=1.0):
    """Dark-theme navy/graphite surface -> Daylight ivory / mist-silver surface."""
    r, g, b = rgb
    h, l, s = hls(rgb)
    mx, mn = max(rgb), min(rgb)
    chroma = (mx - mn) / mx if mx else 0.0
    # semantic dark tints: pill error / connected / error toasts
    if r - max(g, b) >= 4 and (h >= 320 or h <= 12):
        base = (247, 232, 229) if alpha >= 0.9 else (250, 236, 232)
        return base, alpha
    if g - max(r, b) >= 2 and 120 <= h <= 190:
        return (231, 244, 237), alpha
    if b >= r and chroma >= 0.12 and 190 <= h <= 250:
        target_h, target_s = 214.0, clamp(s * 0.62, 0.10, 0.23)
    elif r >= b and chroma >= 0.10 and 20 <= h <= 65:
        target_h, target_s = 38.0, clamp(s * 0.72, 0.14, 0.30)
    else:
        if b > r:
            target_h, target_s = 214.0, 0.12
        else:
            target_h, target_s = 40.0, 0.17
    opaque_like = alpha >= 0.88
    lsrc = clamp(l, 0.02, 0.16)
    if opaque_like:
        target_l = 0.925 + (lsrc - 0.02) / 0.14 * 0.043
        target_l = clamp(target_l, 0.925, 0.968)
    else:
        target_l = 0.900 + (lsrc - 0.02) / 0.14 * 0.028
        target_l = clamp(target_l, 0.900, 0.928)
    return rgb_from_hls(target_h, target_l, target_s), alpha

def gold_fill(rgb):
    h, l, s = hls(rgb)
    tl = 0.37 + (clamp(l, 0.35, 0.86) - 0.35) * 0.62
    ts = clamp(s * 0.94, 0.34, 0.66)
    return rgb_from_hls(clamp(h, 35.0, 43.0), clamp(tl, 0.37, 0.66), ts)

def vivid_bg(rgb):
    """Bright saturated fills (progress bars, LEDs, dots) -> deeper Daylight tone."""
    h, l, s = hls(rgb)
    tl = 0.385 + (clamp(l, 0.40, 0.90) - 0.45) * 0.52
    ts = clamp(s * 0.96, 0.25, 0.78)
    return rgb_from_hls(h, clamp(tl, 0.30, 0.62), ts)

def semantic_target(rgb):
    fam = family(rgb)
    if fam == 'amber':
        return AMBER
    if fam == 'gold':
        return (132, 96, 40)
    if fam == 'rose':
        return ROSE
    if fam == 'green':
        return GREEN
    if fam == 'teal':
        return TEAL
    if fam == 'blue':
        return BLUE
    if fam == 'violet':
        return VIOLET
    return INK_RGB

def map_rgb(rgb, alpha, role, prop, selector):
    """Return (rgb, alpha) in Daylight for one source colour token."""
    mx, mn = max(rgb), min(rgb)
    y = lum(rgb)
    page = selector[0] if isinstance(selector, tuple) else ''
    sel = selector[1] if isinstance(selector, tuple) else str(selector)
    if role == 'fg':
        out, a = fg_colour(rgb, alpha)
        if alpha < 0.999 and y >= 0.115:
            a = min(1.0, alpha * 1.6)
        return out, a
    if role == 'bg':
        # warm-white sheen on a luminous gold button stays luminous
        if min(rgb) >= 195 and alpha < 0.999 and is_warm_light(rgb) and (mx - mn) / mx < 0.16:
            return rgb, alpha
        # light neutral overlays -> dark ink overlays
        if min(rgb) >= 195 and (mx - mn) / mx < 0.14:
            return INK_RGB, min(1.0, alpha * 1.22)
        if y < 0.03 and alpha >= 0.999:
            return surface_colour(rgb, alpha)
        fam = family(rgb)
        if y < 0.11:
            # dark translucent surfaces / dark fills; gold gradient stops stay warm metal
            if fam in ('gold', 'amber') and alpha >= 0.999 and hls(rgb)[1] >= 0.30 and (mx - mn) / mx >= 0.30:
                return gold_fill(rgb), alpha
            return surface_colour(rgb, alpha)
        if fam in ('gold', 'amber'):
            if alpha < 0.999:
                return (164, 123, 56), min(1.0, alpha * 1.12)
            return gold_fill(rgb), alpha
        if fam == 'neutral':
            h, l, s = hls(rgb)
            return rgb_from_hls(214.0, clamp(l * 0.62, 0.40, 0.55), 0.10), alpha
        target = semantic_target(rgb)
        if alpha < 0.999:
            return target, min(1.0, alpha * 1.08)
        return vivid_bg(rgb), alpha
    if role == 'border':
        if y < 0.11:
            return rgb, alpha
        if min(rgb) >= 190 and (mx - mn) / mx < 0.15:
            return INK_RGB, min(1.0, alpha * 1.38)
        if is_warm_light(rgb):
            return (132, 96, 42), min(1.0, alpha * 1.25)
        fam = family(rgb)
        if fam in ('gold', 'amber'):
            target = (128, 93, 39) if fam == 'gold' else AMBER
            return target, min(1.0, alpha * 1.45)
        if fam == 'neutral':
            g = srgb_from_y(min(0.20, y * 0.5 + 0.03))
            return (int(g * 0.96), int(g * 0.985), int(g * 1.04)), alpha
        target = semantic_target(rgb)
        return target, min(1.0, alpha * 1.45)
    if role == 'shadow':
        if min(rgb) >= 200 and (mx - mn) / mx < 0.22:
            return (255, 252, 242) if is_warm_light(rgb) else (255, 255, 255), min(1.0, alpha * 1.25)
        if y < 0.10 or max(rgb) < 90:
            return SHADOW_RGB, min(0.36, alpha * 0.36)
        fam = family(rgb)
        if fam == 'gold':
            return (150, 108, 44), min(0.75, alpha * 0.62)
        if fam == 'amber':
            return AMBER, min(0.8, alpha * 0.9)
        if fam == 'neutral':
            g = srgb_from_y(min(0.22, y * 0.45 + 0.03))
            return (g, g, g), min(0.5, alpha * 0.75)
        return semantic_target(rgb), min(1.0, alpha * 1.12)
    return fg_colour(rgb, alpha)

# --------------------------------------------------------------------------- declaration transform
HEX_RE = r'#[0-9a-fA-F]{8}\b|#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{4}\b|#[0-9a-fA-F]{3}\b'
RGBA_RE = r'rgba?\(\s*[\d.]+\s*,\s*[\d.]+\s*,\s*[\d.]+\s*(?:,\s*[\d.]+%?\s*)?\)'
COLOR_TOKEN_RE = re.compile(r'(?P<hex>' + HEX_RE + r')|(?P<fn>' + RGBA_RE + r')')

def parse_token(tok):
    if tok.startswith('#'):
        h = tok[1:]
        if len(h) in (3, 4):
            h = ''.join(c * 2 for c in h)
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        a = int(h[6:8], 16) / 255.0 if len(h) == 8 else 1.0
        return (r, g, b), a
    m = re.match(r'rgba?\(([^)]*)\)', tok)
    parts = [p.strip() for p in re.split(r'[,\s/]+', m.group(1).strip()) if p.strip()]
    r, g, b = [float(p) for p in parts[:3]]
    a = 1.0
    if len(parts) >= 4:
        ps = parts[3]
        a = float(ps[:-1]) / 100.0 if ps.endswith('%') else float(ps)
    return (int(round(r)), int(round(g)), int(round(b))), a

SKIP_SELECTOR_RE = re.compile(r'::backdrop|\.viewer\b|#locRes\b|#locText\b|\.vsep\b')

def prop_role(prop):
    if prop in ('color', '-webkit-text-fill-color', 'caret-color', 'text-decoration-color', 'column-rule-color'):
        return 'fg'
    if prop in ('background', 'background-color', 'background-image'):
        return 'bg'
    if prop.startswith('border') or prop in ('outline', 'outline-color'):
        return 'border'
    if prop in ('box-shadow', 'text-shadow'):
        return 'shadow'
    if prop in ('fill', 'stroke'):
        return 'fg'
    if prop == 'scrollbar-color':
        return 'bg'
    if prop.startswith('--'):
        n = prop.lower()
        if 'shadow' in n or 'glow' in n:
            return 'shadow'
        if 'rim' in n or 'line' in n or 'border' in n:
            return 'border'
        if 'soft' in n or n.endswith('-bg') or 'surface' in n or 'canvas' in n or 'inset' in n:
            return 'bg'
        if any(k in n for k in ('stat-value', 'stat-accent', 'text', 'value', 'accent', 'gold', 'ivory', 'info', 'success', 'warn', 'danger', 'focus', 'purple', 'blue')):
            return 'fg'
        return 'bg'
    return None

URL_RE = re.compile(r'url\([^)]*\)')

def transform_value(value, role, prop, selector, page):
    protected = []
    def _hold(m):
        protected.append(m.group(0))
        return '\x00%d\x00' % (len(protected) - 1)
    v = URL_RE.sub(_hold, value)
    def _sub(m):
        tok = m.group(0)
        rgb, a = parse_token(tok)
        out, oa = map_rgb(rgb, a, role, prop, (page, selector))
        return rgba(out, oa)
    v2 = COLOR_TOKEN_RE.sub(_sub, v)
    for i, p in enumerate(protected):
        v2 = v2.replace('\x00%d\x00' % i, p)
    return v2

# --------------------------------------------------------------------------- CSS parsing
def strip_comments(css):
    return re.sub(r'/\*.*?\*/', '', css, flags=re.S)

def parse_rules(css):
    """Return list of (at_context_list, selector, [(prop, value, important)]) in source order."""
    css = strip_comments(css)
    n = len(css)
    i = 0
    out = []
    scopes = []
    while i < n:
        ch = css[i]
        if ch.isspace():
            i += 1; continue
        if ch == '}':
            if scopes: scopes.pop()
            i += 1; continue
        j = i
        while j < n and css[j] not in '{};':
            if css[j] in '"\'':
                q = css[j]; j += 1
                while j < n and css[j] != q:
                    if css[j] == '\\': j += 1
                    j += 1
            j += 1
        if j >= n: break
        prelude = css[i:j].strip()
        if css[j] == ';':
            i = j + 1; continue
        if css[j] == '}':
            continue
        if prelude.startswith('@'):
            low = prelude.lower()
            if low.startswith('@media') or low.startswith('@supports') or low.startswith('@layer') or low.startswith('@container'):
                scopes.append(prelude); i = j + 1; continue
            depth = 1; k = j + 1
            while k < n and depth:
                if css[k] == '{': depth += 1
                elif css[k] == '}': depth -= 1
                k += 1
            i = k; continue
        k = j + 1; depth = 1
        while k < n and depth:
            c = css[k]
            if c == '{': depth += 1
            elif c == '}': depth -= 1
            elif c in '"\'':
                q = c; k += 1
                while k < n and css[k] != q:
                    if css[k] == '\\': k += 1
                    k += 1
            k += 1
        block = css[j + 1:k - 1]
        decls = []
        for raw in re.split(r';(?![^(]*\))', block):
            raw = raw.strip()
            if not raw or ':' not in raw: continue
            p, v = raw.split(':', 1)
            p = p.strip(); v = v.strip()
            if not re.match(r'^-?[-a-zA-Z][-a-zA-Z0-9]*$', p): continue
            imp = False
            if re.search(r'!\s*important\s*$', v):
                imp = True; v = re.sub(r'\s*!\s*important\s*$', '', v).strip()
            decls.append((p, v, imp))
        out.append((list(scopes), prelude, decls))
        i = k; continue
    return out

def split_selectors(sel):
    parts, buf, depth = [], '', 0
    for ch in sel:
        if ch in '([': depth += 1
        elif ch in ')]': depth -= 1
        if ch == ',' and depth == 0:
            parts.append(buf.strip()); buf = ''
        else:
            buf += ch
    if buf.strip(): parts.append(buf.strip())
    return parts

SCOPE = 'html[data-theme="light"]'

def scope_selector(sel):
    out = []
    for part in split_selectors(sel):
        p = part.strip()
        if not p: continue
        low = p.lower()
        if low.startswith(':root'):
            rest = p[5:].lstrip()
            out.append(SCOPE + (' ' + rest if rest else ''))
        elif low.startswith('html'):
            out.append('html[data-theme="light"]' + p[4:])
        else:
            out.append(SCOPE + ' ' + p)
    return ', '.join(out)

# --------------------------------------------------------------------------- builder
def build_page(css_text, page, light_vars, manual_css='', dark_manual=''):
    rules = parse_rules(css_text)
    out = []
    out.append('/* Daylight Salon (light) overrides for %s — GENERATED from web/%s.css by tools/theme_build.py.\n   Do not hand-edit colour values here; tune tools/theme_build.py + tools/theme_tokens.json and rerun it. */\n' % (page, page))
    if light_vars:
        out.append(SCOPE + ' {')
        for k, v in light_vars.items():
            out.append('  %s: %s;' % (k, v))
        out.append('}\n')
    emitted = 0
    for scopes, sel, decls in rules:
        if sel.strip().startswith(':root'):
            continue
        if SKIP_SELECTOR_RE.search(sel):
            continue
        if any('forced-colors' in s for s in scopes):
            continue
        changed = []
        for prop, val, imp in decls:
            role = prop_role(prop)
            if not role: continue
            nv = transform_value(val, role, prop, sel, page)
            if nv != val:
                changed.append((prop, nv, imp))
        if not changed:
            continue
        scoped = scope_selector(sel)
        indent = '  ' * len(scopes)
        for s in scopes:
            out.append(indent + s + ' {')
            indent += '  '
        out.append(indent + scoped + ' {')
        for prop, nv, imp in changed:
            out.append(indent + '  %s: %s%s;' % (prop, nv, ' !important' if imp else ''))
        out.append(indent + '}')
        for s in reversed(scopes):
            indent = indent[:-2]
            out.append(indent + '}')
        out.append('')
        emitted += 1
    if manual_css:
        out.append('/* -------- hand-authored Daylight refinements -------- */')
        out.append(manual_css.strip())
        out.append('')
    if dark_manual:
        out.append('/* -------- hand-authored Moonlit refinements (AA polish; dark default palette kept) -------- */')
        out.append(dark_manual.strip())
        out.append('')
    return '\n'.join(out) + '\n', emitted

if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser()
    _ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap.add_argument('--web', default=os.path.join(_ROOT, 'web'))
    ap.add_argument('--out', default=os.path.join(_ROOT, 'web'))
    ap.add_argument('--page', default='')
    ap.add_argument('--tokens', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'theme_tokens.json'))
    a = ap.parse_args()
    pages = [a.page] if a.page else ['overview', 'daily', 'gacha', 'logs', 'settings', 'independent']
    tokens = json.load(open(a.tokens, encoding='utf-8')) if os.path.exists(a.tokens) else {}
    os.makedirs(a.out, exist_ok=True)
    for page in pages:
        css = open(os.path.join(a.web, page + '.css'), encoding='utf-8-sig').read()
        tv = tokens.get(page, {})
        text, n = build_page(css, page, tv.get('vars', {}), tv.get('manual', ''), tv.get('dark_manual', ''))
        path = os.path.join(a.out, 'csp_theme_light_%s.css' % page)
        open(path, 'w', encoding='utf-8', newline='\n').write(text)
        print('%-12s rules=%d bytes=%d -> %s' % (page, n, len(text.encode('utf-8')), path))

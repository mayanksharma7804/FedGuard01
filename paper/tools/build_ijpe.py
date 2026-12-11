# -*- coding: utf-8 -*-
"""Build the IJPE manuscript (.docx) from the journal's template and paper/ijpe/content.py.

usage: python paper/tools/build_ijpe.py <IJPE-Template.docx> <out_dir> [<work_dir>]
writes <out_dir>/FedGuard_IJPE.docx and <out_dir>/FedGuard_IJPE_marked.docx (text written for this revision
highlighted; paper/tools/mark_changes.py instead highlights the changes against any earlier version)

Format (IJPE template + author guidelines): A4, Times New Roman; title 17 pt, authors 13 pt, affiliation 8 pt
italic; abstract 9 pt between rules; keywords 8 pt; body 10 pt single-spaced with a blank line between paragraphs,
first paragraph of a section unindented, later ones indented 0.63 cm; numbered bold section headings and italic
sub-section headings; table titles above and figure captions below, 8 pt; numbered equations; references 9 pt in
order of first appearance; first-page header/footer; running headers carry only the authors (even pages) or the
title (odd pages) and page numbers are centred in the footer (faculty review, Dec 2026); the blank separator
lines are 7.5 pt (the template allows them to be slightly adjusted) to keep within the 10-page limit.
"""
import copy
import json
import re
import shutil
import struct
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
from lxml import etree

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "paper" / "ijpe"))
import content as C  # noqa: E402

W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
R = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
M = 'http://schemas.openxmlformats.org/officeDocument/2006/math'
PKG = 'http://schemas.openxmlformats.org/package/2006/relationships'
CT = 'http://schemas.openxmlformats.org/package/2006/content-types'
XS = '{http://www.w3.org/XML/1998/namespace}space'
NSDECL = (f'xmlns:w="{W}" xmlns:r="{R}" xmlns:m="{M}" '
          'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
          'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
          'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"')


def q(tag, ns=W):
    return '{%s}%s' % (ns, tag)


def X(xml):
    """Parse an XML fragment that uses the w:/r:/m:/wp:/a:/pic: prefixes."""
    el = etree.fromstring(f'<root {NSDECL}>{xml}</root>')
    return el[0]


def esc(s):
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


TEXT_W = 11906 - 2 * 1300          # A4 width minus left/right margins (twips)
MARK = False                       # set per build: highlight text written for this revision


# =============================================================================================== runs and markup
def rpr(sz=20, b=False, i=False, color=None, va=None, highlight=False, position=None, font=None):
    parts = []
    if font:
        parts.append(f'<w:rFonts w:ascii="{font}" w:hAnsi="{font}" w:cs="{font}"/>')
    if b:
        parts += ['<w:b/>', '<w:bCs/>']
    if i:
        parts += ['<w:i/>', '<w:iCs/>']
    if color:
        parts.append(f'<w:color w:val="{color}"/>')
    if position:
        parts.append(f'<w:position w:val="{position}"/>')
    parts += [f'<w:sz w:val="{sz}"/>', f'<w:szCs w:val="{sz}"/>']
    if highlight:
        parts.append('<w:highlight w:val="yellow"/>')
    if va:
        parts.append(f'<w:vertAlign w:val="{va}"/>')
    return '<w:rPr>' + ''.join(parts) + '</w:rPr>'


# symbols that Times New Roman lacks (script letters, double-struck letters, norms, ceilings, set membership):
# set them in Cambria Math explicitly instead of leaving the choice to Word's font fallback
MATHCH = re.compile('([\U0001D400-\U0001D7FFℋℬℳ‖∈∉⌈-⌋∼]+)')


def run(text, **kw):
    parts = MATHCH.split(text)
    if len(parts) == 1:
        return f'<w:r>{rpr(**kw)}<w:t xml:space="preserve">{esc(text)}</w:t></w:r>'
    out = []
    for j, seg in enumerate(parts):
        if seg:
            k2 = dict(kw, font='Cambria Math', i=False) if j % 2 else kw
            out.append(f'<w:r>{rpr(**k2)}<w:t xml:space="preserve">{esc(seg)}</w:t></w:r>')
    return ''.join(out)


TOKEN = re.compile(r'(\{(?:i|b|sub|sup|isub|isup):[^{}]*\})')


def runs_from_markup(text, sz=20, highlight=False, base_italic=False):
    out = []
    for tok in TOKEN.split(text):
        if not tok:
            continue
        m = re.fullmatch(r'\{(i|b|sub|sup|isub|isup):([^{}]*)\}', tok)
        if not m:
            out.append(run(tok, sz=sz, i=base_italic, highlight=highlight))
            continue
        kind, val = m.groups()
        out.append(run(val, sz=sz, highlight=highlight, b=kind == 'b',
                       i=kind in ('i', 'isub', 'isup') or base_italic,
                       va={'sub': 'subscript', 'isub': 'subscript', 'sup': 'superscript',
                           'isup': 'superscript'}.get(kind)))
    return ''.join(out)


# =============================================================================================== cross-references
class Refs:
    def __init__(self):
        self.cite_order, self.sec, self.fig, self.tab, self.eq = [], {}, {}, {}, {}
        self.mentions = []                 # (kind, label) in order of first mention, for the order check

    def cite(self, keys):
        nums = []
        for k in keys.split(','):
            k = k.strip()
            if k not in C.REFS:
                raise SystemExit(f'unknown reference key {k}')
            if k not in self.cite_order:
                self.cite_order.append(k)
            nums.append(self.cite_order.index(k) + 1)
        if len(nums) >= 3 and nums == list(range(nums[0], nums[0] + len(nums))):
            return f'[{nums[0]}]-[{nums[-1]}]'          # a consecutive run is cited as a range
        return ', '.join(f'[{n}]' for n in nums)

    def resolve(self, text):
        text = re.sub(r'\[\[([A-Z0-9_,]+)\]\]', lambda m: self.cite(m.group(1)), text)

        def xref(m):
            kind, label = m.groups()
            table = self.eq if kind == 'eqn' else getattr(self, kind)
            if kind in ('fig', 'tab') and (kind, label) not in self.mentions:
                self.mentions.append((kind, label))
            if label not in table:
                raise SystemExit(f'unresolved {kind}:{label}')
            n = table[label]
            return {'sec': str(n), 'fig': f'Figure {n}', 'tab': f'Table {n}', 'eq': f'Eq. ({n})', 'eqn': f'({n})'}[kind]
        return re.sub(r'\{(sec|fig|tab|eqn|eq):([a-z0-9_]+)\}', xref, text)


def number_blocks(refs):
    h1 = h2 = f = t = e = 0
    for blk in C.BODY:
        if blk[0] == 'h1':
            h1 += 1; h2 = 0
            refs.sec[blk[2]] = h1
        elif blk[0] == 'h2':
            h2 += 1
            refs.sec[blk[2]] = f'{h1}.{h2}'
        elif blk[0] == 'fig':
            f += 1; refs.fig[blk[2]] = f
        elif blk[0] == 'tab':
            t += 1; refs.tab[blk[2]] = t
        elif blk[0] == 'eq':
            e += 1; refs.eq[blk[2]] = e


# =============================================================================================== paragraphs
def para(ppr, runs_xml):
    return X(f'<w:p><w:pPr>{ppr}</w:pPr>{runs_xml}</w:p>')


# Empty separator line between body blocks. The template's default is 10 pt and it allows the size to be
# "slightly adjusted"; 7.5 pt is used so the paper stays within the journal's 10-page limit.
GAP = 15


def blank(sz=20, keep_next=False):
    return X(f'<w:p><w:pPr><w:pStyle w:val="BodyText"/>{"<w:keepNext/>" if keep_next else ""}'
             f'<w:rPr><w:sz w:val="{sz}"/><w:szCs w:val="{sz}"/></w:rPr></w:pPr></w:p>')


def body_para(text, first, highlight):
    ind = '<w:ind w:left="140" w:right="139"/>' if first else '<w:ind w:left="140" w:right="139" w:firstLine="360"/>'
    return para(f'<w:pStyle w:val="BodyText"/>{ind}<w:jc w:val="both"/>', runs_from_markup(text, 20, highlight))


def heading1(text, numbered=True):
    num = '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="2"/></w:numPr>' if numbered else ''
    tabs = '<w:tabs><w:tab w:val="left" w:pos="342"/></w:tabs>' if numbered else ''
    ind = '<w:ind w:hanging="201"/>' if numbered else ''
    return para(f'<w:pStyle w:val="61"/><w:keepNext/>{num}{tabs}{ind}', run(text, sz=20, b=True))


def heading2(text):
    return para('<w:pStyle w:val="ListParagraph"/><w:keepNext/><w:numPr><w:ilvl w:val="1"/><w:numId w:val="2"/>'
                '</w:numPr><w:tabs><w:tab w:val="left" w:pos="491"/></w:tabs><w:ind w:hanging="350"/>'
                '<w:rPr><w:i/><w:sz w:val="20"/></w:rPr>', run(text, sz=20, i=True))


# =============================================================================================== equations (OMML)
def mr(t, plain=False):
    sty = '<m:rPr><m:sty m:val="p"/></m:rPr>' if plain else ''
    return (f'<m:r>{sty}<w:rPr><w:rFonts w:ascii="Cambria Math" w:hAnsi="Cambria Math"/><w:sz w:val="20"/>'
            f'</w:rPr><m:t xml:space="preserve">{esc(t)}</m:t></m:r>')


def P(t):            # plain (upright) text inside an equation
    return mr(t, plain=True)


def V(t):            # italic variable
    return mr(t)


def sub(e, s):
    return f'<m:sSub><m:e>{e}</m:e><m:sub>{s}</m:sub></m:sSub>'


def sup(e, s):
    return f'<m:sSup><m:e>{e}</m:e><m:sup>{s}</m:sup></m:sSup>'


def subsup(e, s, p):
    return f'<m:sSubSup><m:e>{e}</m:e><m:sub>{s}</m:sub><m:sup>{p}</m:sup></m:sSubSup>'


def frac(n, d):
    return f'<m:f><m:num>{n}</m:num><m:den>{d}</m:den></m:f>'


def rad(e):
    return f'<m:rad><m:radPr><m:degHide m:val="1"/></m:radPr><m:deg/><m:e>{e}</m:e></m:rad>'


def T(t):            # ordinary text inside an equation (metric names, labels): no math spacing or italics
    return (f'<m:r><m:rPr><m:nor/></m:rPr><w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman"/>'
            f'<w:sz w:val="20"/></w:rPr><m:t xml:space="preserve">{esc(t)}</m:t></m:r>')


def lfrac(n, d):     # linear fraction n/d
    return f'<m:f><m:fPr><m:type m:val="lin"/></m:fPr><m:num>{n}</m:num><m:den>{d}</m:den></m:f>'


def delim(e, beg, end):
    return f'<m:d><m:dPr><m:begChr m:val="{beg}"/><m:endChr m:val="{end}"/></m:dPr><m:e>{e}</m:e></m:d>'


def paren(e):
    return delim(e, '(', ')')


def brack(e):
    return delim(e, '[', ']')


def brace(e):
    return delim(e, '{', '}')


def norm(e):
    return delim(e, '‖', '‖')


def absv(e):
    return delim(e, '|', '|')


def ceil(e):
    return delim(e, '⌈', '⌉')


def floor(e):
    return delim(e, '⌊', '⌋')


def nary(sub_e, e, sup_e='', chr_='∑'):
    hide = ('' if sub_e else '<m:subHide m:val="1"/>') + ('' if sup_e else '<m:supHide m:val="1"/>')
    return (f'<m:nary><m:naryPr><m:chr m:val="{chr_}"/><m:limLoc m:val="undOvr"/>{hide}</m:naryPr>'
            f'<m:sub>{sub_e}</m:sub><m:sup>{sup_e}</m:sup><m:e>{e}</m:e></m:nary>')


def lim_low(name, lim, e):   # min / arg min with the variable written underneath
    return (f'<m:func><m:fName><m:limLow><m:e>{P(name)}</m:e><m:lim>{lim}</m:lim></m:limLow></m:fName>'
            f'<m:e>{e}</m:e></m:func>')


def tilde(e):
    return f'<m:acc><m:accPr><m:chr m:val="̃"/></m:accPr><m:e>{e}</m:e></m:acc>'


def vk(base, s='k'):         # italic symbol with an italic subscript, e.g. x_k
    return sub(V(base), V(s))


SEP = P(',') + P('  ')                       # comma and two em spaces between parts of one equation
k_, t_, d_ = V('k'), V('t'), V('d')
T1 = V('t') + P('+') + P('1')
xk, sk, nuk, rk, Bk, Tk, nk, ak, bk, sigk = (vk(c) for c in ('x', 's', 'ν', 'r', 'B', 'T', 'n', 'a', 'b', 'σ'))
ID = sub(V('I'), d_)
REFF = subsup(V('r'), P('eff') + P(',') + k_, P('2'))


def sum_k(e, var='k', top='K'):
    return nary(V(var) + P('=') + P('1'), e, V(top))


EQUATIONS = {
    # 3.1 problem formulation
    'objective': sup(V('w'), P('*')) + P(' = ') + lim_low('arg min', V('w'), sum_k(frac(nk, V('N')) + vk('F') + paren(V('w'))))
                 + SEP + vk('F') + paren(V('w')) + P(' = ') + frac(P('1'), nk)
                 + nary(paren(V('u') + P(', ') + V('y')) + P(' ∈ ') + sub(P('𝒟'), k_),
                        P('ℓ') + paren(sub(V('f'), V('w')) + paren(V('u')) + P(', ') + V('y'))),
    'fedavg': subsup(V('x'), k_, t_) + P(' = ') + subsup(V('w'), k_, t_) + P(' − ') + sup(V('w'), t_)
              + SEP + sup(V('w'), T1) + P(' = ') + sup(V('w'), t_) + P(' + ') + sum_k(frac(nk, V('N')) + subsup(V('x'), k_, t_)),
    'dpsgd': V('w') + P(' ← ') + V('w') + P(' − ') + frac(V('η'), Bk)
             + paren(nary(V('i') + P(' ∈ ') + P('ℬ'), sub(P('clip'), V('C')) + paren(sub(V('g'), V('i')))) + P(' + ') + V('ξ'))
             + SEP + V('ξ') + P(' ∼ ') + P('𝒩') + paren(P('0, ') + subsup(V('σ'), k_, P('2')) + sup(V('C'), P('2')) + ID),
    'dpdef': P('Pr') + brack(P('ℳ') + paren(P('𝒟')) + P(' ∈ ') + P('𝒮')) + P(' ≤ ') + sup(P('e'), vk('ε'))
             + P(' Pr') + brack(P('ℳ') + paren(P('𝒟′')) + P(' ∈ ') + P('𝒮')) + P(' + ') + vk('δ'),
    # 3.3 noise model
    'noise': xk + P(' = ') + sk + P(' + ') + nuk + SEP + nuk + P(' ∼ ') + P('𝒩')
             + paren(P('0, ') + sup(paren(frac(V('η') + sigk + V('C'), Bk)), P('2')) + Tk + ID),
    'radius': rk + P(' = ') + rad(P('𝔼') + sup(norm(nuk), P('2'))) + P(' = ')
              + frac(V('η') + sigk + V('C') + rad(Tk + d_), Bk),
    'conc': frac(P('sd') + paren(sup(norm(nuk), P('2'))), P('𝔼') + sup(norm(nuk), P('2'))) + P(' = ') + rad(frac(P('2'), d_))
            + SEP + frac(P('sd') + paren(norm(nuk)), P('𝔼') + norm(nuk)) + P(' ≈ ') + frac(P('1'), rad(P('2') + d_)),
    'dist': P('𝔼') + sup(norm(xk + P(' − ') + V('z')), P('2')) + P(' ≈ ')
            + sup(norm(sk + P(' − ') + sub(V('s'), V('z'))), P('2')) + P(' + ') + REFF,
    # 3.4 noise-aware trust weighting
    'autogm': lim_low('min', V('z') + P(', ') + V('a') + P(' ∈ ') + sub(P('Δ'), V('K')),
                      sum_k(ak + norm(xk + P(' − ') + V('z'))) + P(' + ') + frac(V('λ'), P('2')) + sup(norm(V('a')), P('2'))),
    'reff': REFF + P(' = ') + sup(paren(P('1 − ') + bk), P('2')) + subsup(V('r'), k_, P('2')) + P(' + ')
            + nary(V('j') + P(' ≠ ') + k_, subsup(V('b'), V('j'), P('2')) + subsup(V('r'), V('j'), P('2')))
            + SEP + bk + P(' = ') + frac(ak + subsup(P('dist'), k_, P('−1')),
                                         sum_k(vk('a', 'j') + subsup(P('dist'), V('j'), P('−1')), var='j')),
    'residual': sub(P('res'), k_) + P(' = ') + rad(P('max') + paren(
        P('0, ') + subsup(P('dist'), k_, P('2')) + P(' − ') + REFF + P(' − ') + sub(V('z'), P('tol')) + REFF
        + rad(frac(P('2'), d_)))),
    'allowance': V('s') + P(' = ') + P('max') + paren(
        P('med') + paren(P('res')) + P(' + 2 · 1.4826 · MAD') + paren(P('res')) + P(',  ')
        + P('med') + paren(sub(V('r'), P('eff'))) + sup(paren(frac(P('2'), d_)), frac(P('1'), P('4')))),
    'weights': sub(V('e'), k_) + P(' = max') + paren(P('0, ') + sub(P('res'), k_) + P(' − ') + V('s'))
               + SEP + V('a') + P(' = ') + sub(P('Π'), P('Δ')) + paren(frac(P('−') + V('e'), V('λ') + V('s'))),
    'weiszfeld': V('z') + P(' ← ') + sum_k(bk + xk) + SEP + sup(V('w'), T1) + P(' = ') + sup(V('w'), t_) + P(' + ') + V('z'),
    # 3.5 implementation
    'account': sigk + P(' = min') + brace(V('σ') + P(' : ') + sub(V('ε'), P('RDP'))
                                          + paren(vk('q') + P(', ') + V('σ') + P(', 40') + Tk + P('; ') + vk('δ'))
                                          + P(' ≤ ') + vk('ε'))
               + SEP + vk('δ') + P(' = ') + frac(P('1'), nk),
    'sampling': vk('q') + P(' = ') + frac(P('1'), ceil(lfrac(nk, V('B')))) + SEP + Tk + P(' = ') + V('E')
                + ceil(lfrac(nk, V('B'))) + SEP + Bk + P(' = ') + floor(nk + vk('q')),
    'attacks': sub(tilde(V('x')), k_) + P(' = −') + xk + T('   (sign flip)') + SEP + sub(tilde(V('x')), k_) + P(' ∼ ')
               + P('𝒩') + paren(P('0, ') + sup(paren(frac(P('10') + norm(xk), rad(d_))), P('2')) + ID) + T('   (Gaussian)'),
    # 4 metrics
    'macro': T('Macro-F1') + P(' = ') + frac(P('1'), V('L'))
             + nary(V('c') + P('=') + P('1'), frac(P('2') + sub(P('TP'), V('c')),
                                                   P('2') + sub(P('TP'), V('c')) + P(' + ') + sub(P('FP'), V('c'))
                                                   + P(' + ') + sub(P('FN'), V('c'))), V('L'))
             + SEP + sub(T('F1'), P('bin')) + P(' = ') + frac(P('2TP'), P('2TP + FP + FN')),
    'hrr': T('HRR') + P(' = ') + frac(P('1'), V('R'))
           + nary(V('t') + P('=') + P('1'), frac(P('1'), absv(P('ℋ')))
                  + nary(k_ + P(' ∈ ') + P('ℋ'), P('𝟙') + brack(subsup(V('a'), k_, t_) + P(' < ') + frac(P('1'), P('2') + V('K')))),
                  V('R'))
           + SEP + V('A') + P(' = ') + frac(P('1'), V('R'))
           + nary(V('t') + P('=') + P('1'), nary(k_ + P(' ∈ ') + P('𝒜'), subsup(V('a'), k_, t_)), V('R')),
}


def equation(key, number):
    """Display-style equation, centred, with its number at the right margin: a borderless 1 x 3 layout row
    (the template itself uses a three-column block for the same purpose)."""
    side = 700
    mid = TEXT_W - 2 * side
    none = ''.join(f'<w:{b} w:val="nil"/>' for b in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'))
    cellpr = lambda w: f'<w:tcPr><w:tcW w:w="{w}" w:type="dxa"/><w:vAlign w:val="center"/></w:tcPr>'
    return X(f'<w:tbl><w:tblPr><w:tblW w:w="{TEXT_W}" w:type="dxa"/><w:jc w:val="center"/>'
             f'<w:tblBorders>{none}</w:tblBorders><w:tblLayout w:type="fixed"/><w:tblCellMar>'
             '<w:left w:w="0" w:type="dxa"/><w:right w:w="0" w:type="dxa"/></w:tblCellMar>'
             '<w:tblLook w:val="0000"/></w:tblPr>'
             f'<w:tblGrid><w:gridCol w:w="{side}"/><w:gridCol w:w="{mid}"/><w:gridCol w:w="{side}"/></w:tblGrid>'
             '<w:tr><w:trPr><w:cantSplit/></w:trPr>'
             f'<w:tc>{cellpr(side)}<w:p><w:pPr><w:spacing w:before="0" w:after="0"/></w:pPr></w:p></w:tc>'
             f'<w:tc>{cellpr(mid)}<w:p><w:pPr><w:spacing w:before="20" w:after="20"/><w:jc w:val="center"/></w:pPr>'
             f'<m:oMathPara><m:oMathParaPr><m:jc m:val="center"/></m:oMathParaPr><m:oMath>{EQUATIONS[key]}</m:oMath>'
             f'</m:oMathPara></w:p></w:tc>'
             f'<w:tc>{cellpr(side)}<w:p><w:pPr><w:spacing w:before="0" w:after="0"/><w:jc w:val="right"/></w:pPr>'
             f'{run(f"({number})", sz=20)}</w:p></w:tc></w:tr></w:tbl>')


# =============================================================================================== figures
class Media:
    def __init__(self, word_dir, rels):
        self.word_dir, self.rels, self.n, self.pic_id = word_dir, rels, 0, 100

    def add(self, png):
        self.n += 1
        name = f'fig{self.n}.png'
        shutil.copyfile(png, self.word_dir / 'media' / name)
        rid = f'rIdFig{self.n}'
        self.rels.append((rid, 'image', f'media/{name}', None))
        return rid, name


def drawing(rid, name, cx, cy, pic_id, descr):
    return (f'<w:r><w:rPr><w:noProof/></w:rPr><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0">'
            f'<wp:extent cx="{cx}" cy="{cy}"/><wp:effectExtent l="0" t="0" r="0" b="0"/>'
            f'<wp:docPr id="{pic_id}" name="{name}" descr="{esc(descr)}"/><wp:cNvGraphicFramePr>'
            f'<a:graphicFrameLocks noChangeAspect="1"/></wp:cNvGraphicFramePr><a:graphic><a:graphicData '
            f'uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic><pic:nvPicPr>'
            f'<pic:cNvPr id="{pic_id}" name="{name}"/><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill>'
            f'<a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm>'
            f'<a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/>'
            f'</a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r>')


def png_size(path):
    with open(path, 'rb') as f:
        return struct.unpack('>II', f.read(24)[16:24])


# =============================================================================================== tables
def cell(text, width, align='left', span=1, vmerge=None, highlight=False, keep_next=False):
    tcpr = f'<w:tcW w:w="{width}" w:type="dxa"/>'
    if span > 1:
        tcpr += f'<w:gridSpan w:val="{span}"/>'
    if vmerge:
        tcpr += '<w:vMerge w:val="restart"/>' if vmerge == 'restart' else '<w:vMerge/>'
    tcpr += '<w:vAlign w:val="center"/>'
    jc = 'center' if align == 'center' else 'left'
    kn = '<w:keepNext/>' if keep_next else ''
    ppr = (f'<w:pStyle w:val="TableParagraph"/>{kn}<w:spacing w:before="20" w:after="20" w:line="240" '
           f'w:lineRule="auto"/><w:ind w:left="0"/><w:jc w:val="{jc}"/>')
    return f'<w:tc><w:tcPr>{tcpr}</w:tcPr><w:p><w:pPr>{ppr}</w:pPr>{runs_from_markup(text, 16, highlight)}</w:p></w:tc>'


def table(header_rows, rows, widths, aligns, note=None, highlight=False):
    """header_rows: list of rows of (text, span, vmerge); rows: list of lists of text."""
    total = sum(widths)
    grid = ''.join(f'<w:gridCol w:w="{w}"/>' for w in widths)
    xml = [f'<w:tbl><w:tblPr><w:tblStyle w:val="TableNormal1"/><w:tblW w:w="{total}" w:type="dxa"/>'
           '<w:jc w:val="center"/><w:tblBorders>'
           + ''.join(f'<w:{s} w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
                     for s in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'))
           + '</w:tblBorders><w:tblLayout w:type="fixed"/><w:tblCellMar><w:left w:w="70" w:type="dxa"/>'
           '<w:right w:w="70" w:type="dxa"/></w:tblCellMar><w:tblLook w:val="01E0"/></w:tblPr>'
           f'<w:tblGrid>{grid}</w:tblGrid>']
    all_rows = [('h', r) for r in header_rows] + [('b', r) for r in rows] + ([('n', note)] if note else [])
    for ri, (kind, r) in enumerate(all_rows):
        last = ri == len(all_rows) - 1
        cells, col = [], 0
        if kind == 'h':
            for text, span, vm in r:
                w = sum(widths[col:col + span])
                cells.append(cell(text, w, 'center', span, vm, highlight, keep_next=not last))
                col += span
        elif kind == 'b':
            for j, text in enumerate(r):
                cells.append(cell(text, widths[j], aligns[j], highlight=highlight, keep_next=not last))
        else:
            cells.append(cell(r, total, 'left', len(widths), highlight=highlight, keep_next=False))
        hdr = '<w:tblHeader/>' if kind == 'h' else ''
        xml.append(f'<w:tr><w:trPr><w:cantSplit/>{hdr}</w:trPr>{"".join(cells)}</w:tr>')
    xml.append('</w:tbl>')
    return X(''.join(xml))


def fmt(x, nd=3, sign=False):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return '-'
    s = f'{x:+.{nd}f}' if sign else f'{x:.{nd}f}'
    if s in ('-0.000', '+0.000') and sign:
        s = '+0.000'
    return s.replace('-', '−')


def ci(m, lo, hi, sign=False):
    return f'{fmt(m, sign=sign)} [{fmt(lo, sign=sign)}, {fmt(hi, sign=sign)}]'


def load_results():
    rel = REPO / 'results' / 'reliability'
    return (pd.read_csv(rel / 'summary_by_method.csv'), pd.read_csv(rel / 'paired_comparisons.csv'),
            json.load(open(rel / 'summary.json')), pd.read_csv(rel / 'mixed_weights_by_budget.csv'),
            pd.read_csv(rel / 'runs_bootstrap.csv'))


def pick(s, exp, method, attack='none', eps=None, alpha=None):
    q_ = (s.experiment == exp) & (s.method == method) & (s.attack == attack)
    if eps is not None:
        q_ &= s.eps.astype(str) == eps
    if alpha is not None:
        q_ &= np.isclose(s.alpha.astype(float), alpha)
    r = s[q_]
    if len(r) != 1:
        raise SystemExit(f'pick({exp}, {method}, {attack}, {eps}, {alpha}) matched {len(r)} rows')
    return r.iloc[0]


def build_tables(refs, hl):
    s, paired, summ, wts, runs = load_results()
    out = {}
    # ---- Table: coverage
    hdr = [[("Ref.", 1, None), ("Framework focus", 1, None), ("Year", 1, None), ("Formal privacy", 1, None),
            ("Byzantine robustness", 1, None), ("Non-IID mitigation", 1, None), ("IDS validation", 1, None),
            ("Total (0-8)", 1, None)]]
    rows = []
    for ref, focus, year, *scores in C.COVERAGE:
        assert all(v in (0, 1, 2) for v in scores) and len(scores) == 4
        cells = [refs.resolve(ref) if ref.startswith('[[') else ref, focus, year] + [str(v) for v in scores] + [str(sum(scores))]
        rows.append(['{b:' + c + '}' for c in cells] if ref == 'This work' else cells)
    out['coverage'] = table(hdr, rows, [1100, 2650, 950, 900, 1050, 950, 900, 750],
                            ['left', 'left', 'center'] + ['center'] * 5, note=C.COVERAGE_NOTE, highlight=hl)
    # ---- Table: setup
    out['setup'] = table([[("Item", 1, None), ("Setting", 1, None)]], [list(r) for r in C.SETUP], [1900, 7300],
                         ['left', 'left'], highlight=hl)
    # ---- Table: baselines without attackers
    def row(label, K, a, e, r, hrr=None, two=False):
        f1 = f'{fmt(r.macro_f1_mean)} (two seeds)' if two else ci(r.macro_f1_mean, r.macro_f1_ci_lo, r.macro_f1_ci_hi)
        return [label, K, a, e, f1, fmt(r.binary_f1_mean), hrr if hrr is not None else '-']
    b = []
    b.append(row("Centralised CNN-LSTM", "-", "-", "∞", pick(s, 'B0', 'Centralised (B0)')))
    for a in (100.0, 0.5, 0.1):
        b.append(row("FedAvg", "5", f"{a:g}", "∞", pick(s, 'B1/B2', 'FedAvg (K=5)', alpha=a)))
    b.append(row("FedAvg, 40 rounds{sup:a}", "5", "0.5", "∞", pick(s, 'B1/B2', 'DP-FedAvg (K=5)', eps='none')))
    for e in ('8.0', '3.0', '1.0'):
        b.append(row("DP-FedAvg", "5", "0.5", e[:-2], pick(s, 'B1/B2', 'DP-FedAvg (K=5)', eps=e)))
    r = pick(s, 'E5', 'FedAvg, no DP'); b.append(row("FedAvg", "10", "0.5", "∞", r, fmt(r.hrr_mean) + "{sup:b}"))
    r = pick(s, 'E5', 'AutoGM, no DP'); b.append(row("AutoGM", "10", "0.5", "∞", r, fmt(r.hrr_mean), two=True))
    r = pick(s, 'E5', 'FedGuard, no DP'); b.append(row("FedGuard", "10", "0.5", "∞", r, fmt(r.hrr_mean), two=True))
    r = pick(s, 'E5', 'DP-FedAvg', eps='3.0'); b.append(row("DP-FedAvg", "10", "0.5", "3", r, fmt(r.hrr_mean) + "{sup:b}"))
    r = pick(s, 'E5', 'AutoGM + DP', eps='3.0'); b.append(row("AutoGM + DP", "10", "0.5", "3", r, fmt(r.hrr_mean)))
    r = pick(s, 'E5', 'FedGuard + DP', eps='3.0'); b.append(row("FedGuard + DP", "10", "0.5", "3", r, fmt(r.hrr_mean)))
    out['base'] = table([[("Method", 1, None), ("K", 1, None), ("α", 1, None), ("ε", 1, None),
                          ("Macro-F1 [95% CI]", 1, None), ("Binary F1", 1, None), ("HRR", 1, None)]],
                        b, [2350, 550, 650, 650, 2400, 1100, 1100],
                        ['left', 'center', 'center', 'center', 'center', 'center', 'center'],
                        note="{sup:a} FedAvg with the 40-round budget of the DP runs. {sup:b} Sample-size weighting "
                             "gives small clients less than 0.5/K; this is not a trust decision. HRR is shown for "
                             "K = 10 only.", highlight=hl)
    # ---- Table: attacks
    attacks = [('label_flip', 'Label flip'), ('sign_flip', 'Sign flip'), ('gaussian', 'Gaussian')]
    hdr = [[("Aggregator", 1, 'restart')] + [(name, 2, None) for _, name in attacks],
           [("", 1, 'continue')] + [x for _ in attacks for x in (("Macro-F1 [95% CI]", 1, None),
                                                                   ("Attackers' share", 1, None))]]
    rows = []
    for meth, eps_ in (('FedAvg, no DP', 'none'), ('DP-FedAvg', '3.0'), ('AutoGM + DP', '3.0'), ('FedGuard + DP', '3.0')):
        cells = [meth]
        for a, _ in attacks:
            r = pick(s, 'E5', meth, attack=a, eps=eps_)
            cells += [ci(r.macro_f1_mean, r.macro_f1_ci_lo, r.macro_f1_ci_hi), fmt(r.attacker_share_mean)]
        rows.append(cells)
    out['attack'] = table(hdr, rows, [1500, 1750, 850, 1750, 850, 1750, 850],
                          ['left'] + ['center'] * 6, highlight=hl)
    # ---- Table: reliability
    def pr(exp, comp, attack, metric):
        r = paired[(paired.experiment == exp) & (paired.comparison == comp) & (paired.attack == attack)
                   & (paired.metric == metric)]
        assert len(r) == 1
        return r.iloc[0]
    e0 = summ['e0']
    pooled = summ['pooled_paired']['E5: FedGuard + DP vs AutoGM + DP (macro-F1)']
    g = pr('E5', 'FedGuard + DP vs DP-FedAvg', 'gaussian', 'macro_f1')
    lf = pr('E5', 'FedGuard + DP vs DP-FedAvg', 'label_flip', 'macro_f1')
    mh = pr('mixed', 'FedGuard + DP vs AutoGM + DP', 'none', 'hrr')
    mm = pr('mixed', 'FedGuard + DP vs AutoGM + DP', 'none', 'macro_f1')
    w1a = wts[(wts.method == 'AutoGM + DP') & (wts.eps_client == 1.0)].iloc[0]
    w1f = wts[(wts.method == 'FedGuard + DP') & (wts.eps_client == 1.0)].iloc[0]
    runs['hw'] = (runs.macro_hi - runs.macro_lo) / 2
    dp_hw, nodp_hw = runs[runs.eps != 'none'].hw, runs[runs.eps == 'none'].hw
    pfmt = lambda p: '<0.001' if p < 0.001 else f'{p:.3f}' if p < 0.05 else f'{p:.2f}'
    rows = [
        ["Noise radius is predictable (E0)", "Measured / predicted, untrained model",
         ci(e0['init']['ratio_mean'], e0['init']['ci_lo'], e0['init']['ci_hi']), f"{e0['init']['pairs']} pairs", "-"],
        ["", "Measured / predicted, trained model",
         ci(e0['warm']['ratio_mean'], e0['warm']['ci_lo'], e0['warm']['ci_hi']), f"{e0['warm']['pairs']} pairs", "-"],
        ["Shared ε = 3: tie with AutoGM", "Macro-F1 difference, 4 attack settings",
         ci(pooled['mean_diff'], pooled['ci_lo'], pooled['ci_hi'], sign=True), f"{pooled['n_pairs']} pairs",
         pfmt(pooled['p_wilcoxon_exact']) + "{sup:W}"],
        ["Shared ε = 3: Gaussian removed", "Macro-F1 difference vs DP-FedAvg",
         ci(g.mean_diff, g.ci_lo, g.ci_hi, sign=True), f"{g.n_pairs} seeds", pfmt(g.p_paired_t)],
        ["Shared ε = 3: label flip not stopped", "Macro-F1 difference vs DP-FedAvg",
         ci(lf.mean_diff, lf.ci_lo, lf.ci_hi, sign=True), f"{lf.n_pairs} seeds", pfmt(lf.p_paired_t)],
        ["Mixed ε: honest clients kept", "HRR difference vs AutoGM",
         ci(mh.mean_diff, mh.ci_lo, mh.ci_hi, sign=True), f"{mh.n_pairs} seeds", pfmt(mh.p_paired_t)],
        ["Mixed ε: no accuracy cost", "Macro-F1 difference vs AutoGM",
         ci(mm.mean_diff, mm.ci_lo, mm.ci_hi, sign=True), f"{mm.n_pairs} seeds", pfmt(mm.p_paired_t)],
        ["Mixed ε: weight of the ε = 1 clients", "Mean (SD), AutoGM / FedGuard",
         f"{fmt(w1a['mean'])} ({fmt(w1a['sd'])}) / {fmt(w1f['mean'])} ({fmt(w1f['sd'])})",
         f"{int(w1a.client_rounds)} client-rounds", "-"],
        ["Test-set sampling", "Bootstrap 95% half-width of macro-F1, median (max)",
         f"DP {fmt(dp_hw.median())} ({fmt(dp_hw.max())}); no DP {fmt(nodp_hw.median())} ({fmt(nodp_hw.max())})",
         f"{len(runs)} runs", "-"],
        ["Repeatability", "|Δ macro-F1|, same / other GPU type",
         f"{summ['determinism']['same_gpu_max_abs_diff']:.3f} / {summ['determinism']['cross_gpu_abs_diff']:.4f}",
         f"{summ['determinism']['same_gpu_repeat_pairs']} / {summ['determinism']['cross_gpu_pairs']} pairs", "-"],
    ]
    out['rel'] = table([[("Finding", 1, None), ("Statistic", 1, None), ("Estimate [95% CI]", 1, None),
                         ("n", 1, None), ("p", 1, None)]], rows, [2300, 2600, 2550, 1250, 600],
                       ['left', 'left', 'center', 'center', 'center'],
                       note="p: paired t-test over seeds; {sup:W} exact Wilcoxon signed-rank test.", highlight=hl)
    # values quoted in the running text must match the tables
    checks = {'pooled tie': (fmt(pooled['mean_diff'], sign=True), '+0.000'), 'gaussian gain': (fmt(g.mean_diff, sign=True), '+0.067'),
              'label loss': (fmt(lf.mean_diff, sign=True), '−0.048'), 'mixed hrr': (fmt(mh.mean_diff, sign=True), '−0.396'),
              'mixed f1': (fmt(mm.mean_diff, sign=True), '−0.005'), 'e0 init': (fmt(e0['init']['ratio_mean']), '1.004'),
              'e0 warm': (fmt(e0['warm']['ratio_mean']), '1.000')}
    for k, (got, want) in checks.items():
        if got != want:
            raise SystemExit(f'text/table mismatch for {k}: data {got}, text {want}')
    return out


# =============================================================================================== references
def reference_runs(e, hl):
    italic_venue = e.get('venue')
    parts = [run(f'{e["authors"]}, “{e["title"]},” ', sz=18, highlight=hl)]
    if e['kind'] == 'arxiv':
        tail = f'arXiv preprint arXiv:{e["arxiv"]}, {e["month"]} {e["year"]}'
        parts.append(run(tail, sz=18, highlight=hl))
        return ''.join(parts)
    if e['kind'] == 'conf':
        parts.append(run('in ', sz=18, highlight=hl))
    parts.append(run(italic_venue, sz=18, i=True, highlight=hl))
    bits = []
    if e.get('vol'):
        bits.append(f'Vol. {e["vol"]}')
    if e.get('no'):
        bits.append(f'No. {e["no"]}')
    if e.get('pages'):
        bits.append(f'pp. {e["pages"]}')
    if e.get('article'):
        bits.append(f'Article {e["article"]}')
    if e.get('place'):
        bits.append(e['place'])
    bits.append(f'{e["month"]} {e["year"]}' if e.get('month') else e['year'])
    parts.append(run(', ' + ', '.join(bits), sz=18, highlight=hl))
    return ''.join(parts)


def reference_para(e, hl):
    return para('<w:pStyle w:val="ListParagraph"/><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr>'
                '<w:tabs><w:tab w:val="left" w:pos="559"/><w:tab w:val="left" w:pos="560"/></w:tabs>'
                '<w:ind w:right="274"/><w:jc w:val="both"/><w:rPr><w:sz w:val="18"/></w:rPr>', reference_runs(e, hl))


# =============================================================================================== headers / footers
HF_NS = f'xmlns:w="{W}" xmlns:r="{R}"'
PAGE_FIELD = ('<w:r><w:rPr><w:sz w:val="18"/></w:rPr><w:fldChar w:fldCharType="begin"/></w:r>'
              '<w:r><w:rPr><w:sz w:val="18"/></w:rPr><w:instrText xml:space="preserve"> PAGE </w:instrText></w:r>'
              '<w:r><w:rPr><w:sz w:val="18"/></w:rPr><w:fldChar w:fldCharType="separate"/></w:r>'
              '<w:r><w:rPr><w:sz w:val="18"/></w:rPr><w:t>2</w:t></w:r>'
              '<w:r><w:rPr><w:sz w:val="18"/></w:rPr><w:fldChar w:fldCharType="end"/></w:r>')
XML_HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'


def corresponding_email():
    """The real address lives in the git-ignored paper/ijpe/private.json; content.py only has a placeholder."""
    pj = REPO / 'paper' / 'ijpe' / 'private.json'
    if pj.exists():
        return json.loads(pj.read_text(encoding='utf-8')).get('email', C.EMAIL)
    return C.EMAIL


def header_first():
    return (f'{XML_HEAD}<w:hdr {HF_NS}><w:p><w:pPr><w:jc w:val="center"/>'
            f'</w:pPr>{run("Available online at ", sz=18)}{run("www.ijpe-online.com", sz=18, color="0000E1")}</w:p></w:hdr>')


# running heads carry text only (faculty review, Dec 2026): authors on even pages, title on odd pages;
# the page number is centred in the footer of every page after the first
def header_even():
    authors = ', '.join(C.AUTHORS[:-1]) + ', and ' + C.AUTHORS[-1]
    return (f'{XML_HEAD}<w:hdr {HF_NS}><w:p><w:pPr><w:jc w:val="center"/></w:pPr>'
            f'{run(authors, sz=16, i=True)}</w:p></w:hdr>')


def header_odd():
    return (f'{XML_HEAD}<w:hdr {HF_NS}><w:p><w:pPr><w:jc w:val="center"/></w:pPr>'
            f'{run(C.TITLE, sz=16, i=True)}</w:p></w:hdr>')


def footer_page():
    return f'{XML_HEAD}<w:ftr {HF_NS}><w:p><w:pPr><w:jc w:val="center"/></w:pPr>{PAGE_FIELD}</w:p></w:ftr>'


def footer_first():
    return (f'{XML_HEAD}<w:ftr {HF_NS}>'
            f'<w:p>{run("*", sz=16, va="superscript")}{run(" Corresponding author.", sz=16)}</w:p>'
            f'<w:p>{run("E-mail address:", sz=16, i=True)}{run(" " + corresponding_email(), sz=16)}</w:p></w:ftr>')


# =============================================================================================== assemble
def build(template, out_path, work, highlight_new):
    if work.exists():
        shutil.rmtree(work)
    with zipfile.ZipFile(template) as z:
        z.extractall(work)
    wd = work / 'word'
    tdoc = etree.parse(str(wd / 'document.xml'))
    troot = tdoc.getroot()
    tbody = troot.find(q('body'))
    T = list(tbody)
    banner_run = copy.deepcopy(T[283].find(q('r')))
    for e in banner_run.findall(q('lastRenderedPageBreak')):
        banner_run.remove(e)

    rels = [('rId1', 'numbering', 'numbering.xml', None), ('rId2', 'styles', 'styles.xml', None),
            ('rId3', 'settings', 'settings.xml', None), ('rId4', 'webSettings', 'webSettings.xml', None),
            ('rId5', 'footnotes', 'footnotes.xml', None), ('rId6', 'endnotes', 'endnotes.xml', None),
            ('rId22', 'image', 'media/image3.png', None), ('rId36', 'fontTable', 'fontTable.xml', None),
            ('rId37', 'theme', 'theme/theme1.xml', None),
            ('rIdHF', 'header', 'header1.xml', None), ('rIdHE', 'header', 'header2.xml', None),
            ('rIdHD', 'header', 'header3.xml', None), ('rIdFF', 'footer', 'footer1.xml', None),
            ('rIdFE', 'footer', 'footer2.xml', None), ('rIdFD', 'footer', 'footer3.xml', None)]
    media = Media(wd, rels)
    refs = Refs()
    number_blocks(refs)
    hl = highlight_new
    els = []
    # ---------------------------------------------------------------- first page block
    els.append(para('<w:jc w:val="center"/>', etree.tostring(banner_run, encoding='unicode')))
    red = lambda t: run(t, sz=16, color='FF0000')
    els.append(para('<w:spacing w:before="9"/><w:jc w:val="center"/>',
                    run('vol. ', sz=16) + red('XX') + run(', no. ', sz=16) + red('X') + run(', ', sz=16)
                    + red('Month 20XX') + run(', pp. ', sz=16) + red('XXXX-XXXX')))
    els.append(para('<w:jc w:val="center"/>', run('DOI: 10.23940/ijpe.', sz=16) + red('XX.XX.pX.XXXXXXXX')))
    els.append(para('<w:pStyle w:val="11"/><w:spacing w:before="262"/><w:ind w:left="0" w:right="0"/><w:jc w:val="center"/>',
                    run(C.TITLE_LINES[0], sz=34) + '<w:r><w:br/></w:r>' + run(C.TITLE_LINES[1], sz=34)))
    a_runs = ''
    for k, name in enumerate(C.AUTHORS):
        if k:
            a_runs += run(', and ' if k == len(C.AUTHORS) - 1 else ', ', sz=26)
        a_runs += run(name, sz=26)
        if k == C.CORRESPONDING:
            a_runs += run('*', sz=17, position=9)
    els.append(para('<w:pStyle w:val="31"/><w:spacing w:before="120"/><w:ind w:left="0" w:right="0"/><w:jc w:val="center"/>', a_runs))
    els.append(para('<w:spacing w:before="40"/><w:ind w:left="0" w:right="0"/><w:jc w:val="center"/>',
                    run(C.AFFILIATION, sz=16, i=True)))
    rule = '<w:pBdr><w:bottom w:val="single" w:sz="6" w:space="1" w:color="000000"/></w:pBdr>'
    els.append(para(f'<w:pStyle w:val="BodyText"/>{rule}<w:rPr><w:sz w:val="16"/></w:rPr>', ''))
    els.append(para('<w:spacing w:before="93"/><w:ind w:left="140"/>', run('Abstract', sz=18, b=True)))
    els.append(blank(20))
    els.append(para('<w:ind w:left="140" w:right="135"/><w:jc w:val="both"/>',
                    runs_from_markup(C.ABSTRACT, 18, False)))
    els.append(blank(20))
    els.append(para('<w:ind w:left="140"/>', run('Keywords', sz=16, i=True) + run(': ' + '; '.join(C.KEYWORDS), sz=16)))
    els.append(blank(16))
    els.append(para('<w:ind w:left="140"/>', run('(Submitted on ', sz=16) + red('xx xx, 20xx') + run('; Revised on ', sz=16)
                    + red('xx xx, 20xx') + run('; Accepted on ', sz=16) + red('xx xx, 20xx') + run(')', sz=16)))
    els.append(blank(16))
    els.append(para('<w:pStyle w:val="BodyText"/><w:ind w:left="140"/>',
                    run('© 20', sz=20) + run('XX', sz=20, color='FF0000') + run(' Totem Publisher, Inc. All rights reserved.', sz=20)))
    els.append(para(f'<w:pStyle w:val="BodyText"/>{rule}<w:rPr><w:sz w:val="12"/></w:rPr>', ''))
    els.append(blank(20))

    # ---------------------------------------------------------------- body
    tables = None
    prev = None
    for blk in C.BODY:
        kind = blk[0]
        if kind == 'h1':
            if prev is not None:
                els.append(blank(GAP))
            els.append(heading1(blk[1]))
            els.append(blank(GAP, keep_next=True))
        elif kind == 'h2':
            if prev not in ('h1',):
                els.append(blank(GAP))
            els.append(heading2(blk[1]))
            els.append(blank(GAP, keep_next=True))
        elif kind == 'p':
            if prev in ('p', 'fig', 'tab'):                    # an equation's continuation follows directly
                els.append(blank(GAP))
            first = prev in ('h1', 'h2', None)
            text = refs.resolve(blk[1])
            if prev == 'eq':                                   # continuation after an equation: no indent
                first = True
            els.append(body_para(text, first, hl and blk[2] == 'new'))
        elif kind == 'eq':
            els.append(equation(blk[1], refs.eq[blk[2]]))
        elif kind == 'fig':
            png_name, width_in, caption = C.FIGURES[blk[1]]
            caption = refs.resolve(caption)
            png = REPO / 'paper' / 'ijpe' / 'figures' / png_name
            rid, name = media.add(png)
            w, h = png_size(png)
            cx = int(width_in * 914400); cy = int(cx * h / w)
            media.pic_id += 1
            els.append(blank(GAP))
            descr = re.sub(r'\{(?:i|b|sub|sup|isub|isup):([^{}]*)\}', r'\1', caption)
            els.append(para('<w:pStyle w:val="BodyText"/><w:keepNext/><w:jc w:val="center"/>',
                            drawing(rid, name, cx, cy, media.pic_id, descr)))
            els.append(para('<w:spacing w:before="17"/><w:ind w:left="140" w:right="139"/><w:jc w:val="center"/>',
                            runs_from_markup(f'Figure {refs.fig[blk[2]]}. {caption}', 16, hl)))
        elif kind == 'tab':
            if tables is None:
                tables = build_tables(refs, hl)
            els.append(blank(GAP))
            title = refs.resolve(C.TABLE_TITLES[blk[1]])
            els.append(para('<w:keepNext/><w:spacing w:before="1"/><w:jc w:val="center"/>',
                            runs_from_markup(f'Table {refs.tab[blk[2]]}. {title}', 16, hl)))
            els.append(tables[blk[1]])
        prev = kind
    # ---------------------------------------------------------------- references
    els.append(blank(GAP))
    els.append(heading1('References', numbered=False))
    els.append(blank(GAP, keep_next=True))
    unused = set(C.REFS) - set(refs.cite_order)
    if unused:
        raise SystemExit(f'references never cited: {sorted(unused)}')
    for key in refs.cite_order:
        els.append(reference_para(C.REFS[key], hl and False))

    # ---------------------------------------------------------------- order checks
    figs = [lab for k, lab in refs.mentions if k == 'fig']
    tabs = [lab for k, lab in refs.mentions if k == 'tab']
    if [refs.fig[x] for x in figs] != sorted(refs.fig.values()) or [refs.tab[x] for x in tabs] != sorted(refs.tab.values()):
        raise SystemExit(f'figures/tables are not first cited in order: {figs} {tabs}')

    # ---------------------------------------------------------------- section properties
    sect = X('<w:sectPr><w:headerReference w:type="even" r:id="rIdHE"/><w:headerReference w:type="default" r:id="rIdHD"/>'
             '<w:headerReference w:type="first" r:id="rIdHF"/><w:footerReference w:type="even" r:id="rIdFE"/>'
             '<w:footerReference w:type="default" r:id="rIdFD"/><w:footerReference w:type="first" r:id="rIdFF"/>'
             '<w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1120" w:right="1300" w:bottom="1247" w:left="1300" '
             'w:header="731" w:footer="567" w:gutter="0"/><w:cols w:space="720"/><w:titlePg/></w:sectPr>')
    for child in list(tbody):
        tbody.remove(child)
    for e in els:
        tbody.append(e)
    tbody.append(sect)
    tdoc.write(str(wd / 'document.xml'), xml_declaration=True, encoding='UTF-8', standalone=True)

    # ---------------------------------------------------------------- package parts
    for f in list(wd.glob('header*.xml')) + list(wd.glob('footer*.xml')):
        f.unlink()
    for f in wd.glob('_rels/header*.rels'):
        f.unlink()
    for f in wd.glob('_rels/footer*.rels'):
        f.unlink()
    for name in ('image1.png', 'image2.jpeg', 'image4.wmf'):
        p = wd / 'media' / name
        if p.exists():
            p.unlink()
    shutil.rmtree(wd / 'embeddings', ignore_errors=True)
    (wd / 'header1.xml').write_text(header_first(), encoding='utf-8')
    (wd / 'header2.xml').write_text(header_even(), encoding='utf-8')
    (wd / 'header3.xml').write_text(header_odd(), encoding='utf-8')
    (wd / 'footer1.xml').write_text(footer_first(), encoding='utf-8')
    (wd / 'footer2.xml').write_text(footer_page(), encoding='utf-8')
    (wd / 'footer3.xml').write_text(footer_page(), encoding='utf-8')
    rel_xml = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>', f'<Relationships xmlns="{PKG}">']
    for rid, typ, target, _ in rels:
        rel_xml.append(f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                       f'relationships/{typ}" Target="{target}"/>')
    rel_xml.append('</Relationships>')
    (wd / '_rels' / 'document.xml.rels').write_text(''.join(rel_xml), encoding='utf-8')
    ctp = work / '[Content_Types].xml'
    ct = etree.parse(str(ctp))
    croot = ct.getroot()
    for o in list(croot):
        pn = o.get('PartName', '')
        if re.match(r'/word/(header|footer)\d+\.xml', pn) or pn.startswith('/word/embeddings/'):
            croot.remove(o)
        if o.get('Extension') in ('bin', 'wmf', 'jpeg'):
            croot.remove(o)
    for part, typ in (('header1', 'header'), ('header2', 'header'), ('header3', 'header'), ('footer1', 'footer'),
                      ('footer2', 'footer'), ('footer3', 'footer')):
        el = etree.SubElement(croot, '{%s}Override' % CT)
        el.set('PartName', f'/word/{part}.xml')
        el.set('ContentType', f'application/vnd.openxmlformats-officedocument.wordprocessingml.{typ}+xml')
    ct.write(str(ctp), xml_declaration=True, encoding='UTF-8', standalone=True)
    # settings: odd/even headers
    sp = wd / 'settings.xml'
    st = etree.parse(str(sp))
    sroot = st.getroot()
    if sroot.find(q('evenAndOddHeaders')) is None:
        later = ['bookFoldRevPrinting', 'bookFoldPrinting', 'bookFoldPrintingSheets', 'drawingGridHorizontalSpacing',
                 'drawingGridVerticalSpacing', 'displayHorizontalDrawingGridEvery', 'displayVerticalDrawingGridEvery',
                 'doNotUseMarginsForDrawingGridOrigin', 'drawingGridHorizontalOrigin', 'drawingGridVerticalOrigin',
                 'doNotShadeFormData', 'noPunctuationKerning', 'characterSpacingControl', 'printTwoOnOne',
                 'strictFirstAndLastChars', 'noLineBreaksAfter', 'noLineBreaksBefore', 'savePreviewPicture',
                 'doNotValidateAgainstSchema', 'saveInvalidXml', 'ignoreMixedContent', 'alwaysShowPlaceholderText',
                 'doNotDemarcateInvalidXml', 'saveXmlDataOnly', 'useXSLTWhenSaving', 'saveThroughXslt',
                 'showXMLTags', 'alwaysMergeEmptyNamespace', 'updateFields', 'hdrShapeDefaults', 'footnotePr',
                 'endnotePr', 'compat', 'docVars', 'rsids', '{%s}mathPr' % M, 'attachedSchema', 'themeFontLang',
                 'clrSchemeMapping', 'doNotIncludeSubdocsInStats', 'doNotAutoCompressPictures', 'forceUpgrade',
                 'captions', 'readModeInkLockDown', 'smartTagType', 'schemaLibrary', 'shapeDefaults',
                 'doNotEmbedSmartTags', 'decimalSymbol', 'listSeparator']
        new = etree.Element(q('evenAndOddHeaders'))
        anchor = None
        for child in sroot:
            local = child.tag if child.tag.startswith('{%s}' % M) else etree.QName(child).localname
            if local in later or child.tag in later:
                anchor = child
                break
        if anchor is not None:
            anchor.addprevious(new)
        else:
            sroot.append(new)
    st.write(str(sp), xml_declaration=True, encoding='UTF-8', standalone=True)
    # core properties
    cp = work / 'docProps' / 'core.xml'
    if cp.exists():
        t = cp.read_text(encoding='utf-8')
        t = re.sub(r'<dc:title>.*?</dc:title>|<dc:title/>', f'<dc:title>{esc(C.TITLE)}</dc:title>', t)
        t = re.sub(r'<dc:creator>.*?</dc:creator>', '<dc:creator></dc:creator>', t)
        t = re.sub(r'<cp:lastModifiedBy>.*?</cp:lastModifiedBy>', '<cp:lastModifiedBy></cp:lastModifiedBy>', t)
        cp.write_text(t, encoding='utf-8')
    # zip: [Content_Types].xml first, no directory entries
    files = sorted((p for p in work.rglob('*') if p.is_file()),
                   key=lambda p: (p.name != '[Content_Types].xml', '_rels' not in p.parts, str(p)))
    with zipfile.ZipFile(out_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        for p in files:
            zf.write(p, p.relative_to(work).as_posix())
    return refs


def main():
    template, out_dir = Path(sys.argv[1]), Path(sys.argv[2])
    work = Path(sys.argv[3]) if len(sys.argv) > 3 else out_dir / '_work'
    out_dir.mkdir(parents=True, exist_ok=True)
    refs = build(template, out_dir / 'FedGuard_IJPE.docx', work, highlight_new=False)
    build(template, out_dir / 'FedGuard_IJPE_marked.docx', work.with_name(work.name + '_m'), highlight_new=True)
    print('references in order:', ', '.join(f'[{i + 1}] {k}' for i, k in enumerate(refs.cite_order)))
    print('sections:', refs.sec)
    print('figures:', refs.fig, 'tables:', refs.tab, 'equations:', refs.eq)


if __name__ == '__main__':
    main()

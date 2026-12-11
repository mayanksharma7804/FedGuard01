# -*- coding: utf-8 -*-
"""Highlight what changed between two versions of a .docx manuscript.

    python paper/tools/mark_changes.py OLD.docx NEW.docx MARKED.docx

Every paragraph of NEW (body text, captions, table titles and table cells) is compared with the paragraphs of
OLD. Renumbering is not treated as a change: citation numbers [n], Figure/Table/Section numbers and equation
numbers are normalised before comparing. A paragraph that matches an old paragraph closely gets only its new or
reworded words highlighted; a paragraph with no close counterpart is highlighted whole. Display equations whose
content is new get their equation number highlighted. Only document.xml is changed; layout is unaffected.
"""
import difflib
import re
import sys
import zipfile
from pathlib import Path

from lxml import etree

W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
M = 'http://schemas.openxmlformats.org/officeDocument/2006/math'
NS = {'w': W, 'm': M}
q = lambda tag: '{%s}%s' % (W, tag)
CLOSE = 0.6            # paragraphs at least this similar are diffed word by word


def norm(text):
    t = re.sub(r'\[\d+\](?:-\[\d+\])?', '[#]', text)
    t = re.sub(r'\b(Figure|Table|Section|Sections)\s+\d+(?:\.\d+)?', r'\1 #', t)
    t = re.sub(r'\(\d+\)', '(#)', t)
    t = re.sub(r'\b\d+\s+to\s+\d+\b', '# to #', t)
    return re.sub(r'\s+', ' ', t).strip()


def para_text(p):
    return ''.join(t.text or '' for t in p.iter(q('t')))


def math_text(el):
    return re.sub(r'\s+', '', ''.join(t.text or '' for t in el.iter('{%s}t' % M))).replace('−', '-')


def load(path):
    with zipfile.ZipFile(path) as z:
        return etree.fromstring(z.read('word/document.xml'))


def tokens(text):
    """Cross-references kept whole (so renumbering normalises away), whitespace, words (decimals kept whole)
    and single punctuation marks."""
    return re.findall(r"\[\d+\](?:-\[\d+\])?|Eqs?\.\s\(\d+\)(?:-\(\d+\))?|(?:Figure|Table|Sections?)\s\d+(?:\.\d+)*"
                      r"|\(\d+\)|\s+|\w[\w\-–'’/×·]*(?:\.\d+)*|[^\w\s]", text)


def changed_spans(new, old):
    """Character spans of `new` that are inserted or replaced relative to `old` (word granularity)."""
    tn, to = tokens(new), tokens(old)
    sm = difflib.SequenceMatcher(None, [norm(x) for x in to], [norm(x) for x in tn], autojunk=False)
    starts, pos = [], 0
    for tok in tn:
        starts.append(pos); pos += len(tok)
    spans = []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op in ('insert', 'replace') and j2 > j1:
            words = [k for k in range(j1, j2) if re.search(r'\w', tn[k])]     # punctuation-only edits are ignored
            if words:
                spans.append((starts[words[0]], starts[words[-1]] + len(tn[words[-1]])))
    return spans


def set_highlight(r):
    rpr = r.find(q('rPr'))
    if rpr is None:
        rpr = etree.Element(q('rPr'))
        r.insert(0, rpr)
    if rpr.find(q('highlight')) is None:
        h = etree.Element(q('highlight')); h.set(q('val'), 'yellow')
        # schema order of run properties: highlight follows the size group and precedes u, vertAlign, lang, ...
        after = [c for c in rpr if etree.QName(c).localname in ('u', 'effect', 'bdr', 'shd', 'fitText', 'vertAlign',
                                                                 'rtl', 'cs', 'em', 'lang', 'eastAsianLayout',
                                                                 'specVanish', 'oMath')]
        if after:
            after[0].addprevious(h)
        else:
            rpr.append(h)


def highlight_ranges(p, spans):
    """Split the text runs of paragraph p at span boundaries and highlight the runs inside the spans."""
    if not spans:
        return
    pos = 0
    for r in list(p.iter(q('r'))):
        ts = r.findall(q('t'))
        if len(ts) != 1:
            pos += sum(len(t.text or '') for t in ts)
            continue
        text = ts[0].text or ''
        a, b = pos, pos + len(text)
        pos = b
        cuts = sorted({a, b} | {x for s in spans for x in s if a < x < b})
        pieces = [(cuts[k], cuts[k + 1]) for k in range(len(cuts) - 1)]
        inside = lambda s, e: any(s >= x and e <= y for x, y in spans)
        if len(pieces) == 1:
            if inside(a, b):
                set_highlight(r)
            continue
        for s, e in pieces:
            nr = etree.fromstring(etree.tostring(r))
            nt = nr.find(q('t'))
            nt.text = text[s - a:e - a]
            nt.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
            if inside(s, e):
                set_highlight(nr)
            r.addprevious(nr)
        r.getparent().remove(r)


def best_match(nt, cands):
    best, best_r = None, 0.0
    for on, ot in cands:
        sm = difflib.SequenceMatcher(None, on, nt, autojunk=False)
        if sm.real_quick_ratio() < best_r or sm.quick_ratio() < best_r:
            continue
        r = sm.ratio()
        if r > best_r:
            best, best_r = ot, r
    return best, best_r


def mark_paragraph(p, exact, cands):
    """Highlight p against old texts: nothing if unchanged, changed words if a close old paragraph exists,
    otherwise the whole paragraph. Returns 'same', 'part' or 'whole'."""
    text = para_text(p)
    if not text.strip() or norm(text) in exact:
        return 'same'
    nt = norm(text)
    best, r = best_match(nt, cands)
    if best is not None and r >= CLOSE and len(nt) > 40:
        highlight_ranges(p, changed_spans(text, best))
        return 'part'
    highlight_ranges(p, [(0, len(text))])
    return 'whole'


def is_equation(tbl):
    return tbl.find('.//{%s}oMath' % M) is not None


def table_cells(tbl):
    return [p for p in tbl.iter(q('p'))]


def header_text(tbl):
    row = tbl.find(q('tr'))
    return norm(' | '.join(para_text(c) for c in row.findall(q('tc')))) if row is not None else ''


def main(old_path, new_path, out_path):
    old, new = load(old_path), load(new_path)
    obody, nbody = old.find(q('body')), new.find(q('body'))
    old_paras = [para_text(p) for p in obody if p.tag == q('p')]
    old_paras = [t for t in old_paras if t.strip()]
    para_exact = {norm(t) for t in old_paras}
    para_cands = [(norm(t), t) for t in old_paras if len(t.strip()) > 3]
    old_tables = []
    for tbl in obody.iter(q('tbl')):
        if is_equation(tbl):
            continue
        texts = [para_text(p) for p in table_cells(tbl)]
        texts = [t for t in texts if t.strip()]
        old_tables.append((header_text(tbl), {norm(t) for t in texts}, [(norm(t), t) for t in texts]))
    old_math = {math_text(m) for m in old.iter('{%s}oMath' % M)}
    count = {'same': 0, 'part': 0, 'whole': 0}
    n_eq = n_tab_new = 0
    for el in nbody:
        if el.tag == q('p'):
            count[mark_paragraph(el, para_exact, para_cands)] += 1
        elif el.tag == q('tbl') and is_equation(el):
            maths = el.findall('.//{%s}oMath' % M)
            if len(maths) == 1 and math_text(maths[0]) not in old_math:
                for p in el.findall('.//' + q('tc'))[-1].iter(q('p')):      # the equation number
                    highlight_ranges(p, [(0, len(para_text(p)))])
                n_eq += 1
        elif el.tag == q('tbl'):
            h = header_text(el)
            scored = [(difflib.SequenceMatcher(None, oh, h, autojunk=False).ratio(), k)
                      for k, (oh, _, _) in enumerate(old_tables)]
            r, k = max(scored) if scored else (0.0, None)
            if k is None or r < 0.5:                       # a table with no counterpart is new as a whole
                exact, cands = set(), []
                n_tab_new += 1
            else:
                _, exact, cands = old_tables[k]
            for p in table_cells(el):
                count[mark_paragraph(p, exact, cands)] += 1
    tmp = Path(out_path).with_suffix('.tmp')
    with zipfile.ZipFile(new_path) as zin, zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == 'word/document.xml':
                data = etree.tostring(new, xml_declaration=True, encoding='UTF-8', standalone=True)
            zout.writestr(item, data)
    tmp.replace(out_path)
    print(f"paragraphs and cells: {count['same']} unchanged, {count['part']} with changed words highlighted, "
          f"{count['whole']} new; {n_eq} new or changed equations; {n_tab_new} new tables")


if __name__ == '__main__':
    main(*sys.argv[1:4])

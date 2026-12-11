"""List the sections of a .docx (page size, margins, columns, header/footer references) and dump headers/footers.

usage: python docx_sections.py <file.docx>
"""
import re
import sys
import zipfile

from lxml import etree

W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
R = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
q = lambda t, ns=W: '{%s}%s' % (ns, t)

z = zipfile.ZipFile(sys.argv[1])
doc = etree.fromstring(z.read('word/document.xml'))
rels = etree.fromstring(z.read('word/_rels/document.xml.rels'))
target = {r.get('Id'): r.get('Target') for r in rels}
body = doc.find(q('body'))


def text_of(xml):
    root = etree.fromstring(xml)
    return ' | '.join(''.join(t.text or '' for t in p.iter(q('t'))) for p in root.iter(q('p'))).strip(' |')


for i, child in enumerate(body):
    sp = child.find('.//' + q('sectPr')) if child.tag == q('p') else (child if child.tag == q('sectPr') else None)
    if sp is None:
        continue
    pg, mar, cols = sp.find(q('pgSz')), sp.find(q('pgMar')), sp.find(q('cols'))
    typ = sp.find(q('type'))
    refs = [(e.tag.split('}')[1], e.get(q('type')), target.get(e.get(q('id'), R))) for e in sp
            if e.tag in (q('headerReference'), q('footerReference'))]
    print(f'[{i}] section ends: type={typ.get(q("val")) if typ is not None else "nextPage"} '
          f'pg={pg.get(q("w")) if pg is not None else None}x{pg.get(q("h")) if pg is not None else None} '
          f'mar(t,b,l,r,h,f)={[mar.get(q(k)) for k in ("top","bottom","left","right","header","footer")] if mar is not None else None} '
          f'cols={cols.get(q("num")) if cols is not None else 1} titlePg={sp.find(q("titlePg")) is not None}')
    for ref in refs:
        print('      ', ref)

print('\nevenAndOddHeaders:', b'evenAndOddHeaders' in z.read('word/settings.xml'))
for name in sorted(n for n in z.namelist() if re.match(r'word/(header|footer)\d+\.xml', n)):
    print(f'{name}: {text_of(z.read(name))[:160]!r}')

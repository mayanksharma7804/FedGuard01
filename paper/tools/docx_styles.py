"""Show selected paragraph styles and numbering definitions of a .docx.

usage: python docx_styles.py <file.docx> <styleId,...> <numId,...>
"""
import re
import sys
import zipfile

from lxml import etree

W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
q = lambda t: '{%s}%s' % (W, t)
z = zipfile.ZipFile(sys.argv[1])
strip = lambda s: re.sub(r' xmlns(:\w+)?="[^"]*"| w:rsid\w*="[^"]*"', '', s)

styles = etree.fromstring(z.read('word/styles.xml'))
dd = styles.find(q('docDefaults'))
print('docDefaults:', strip(etree.tostring(dd, encoding='unicode'))[:600])
for sid in sys.argv[2].split(','):
    for st in styles.findall(q('style')):
        if st.get(q('styleId')) == sid:
            print(f'--- style {sid}:', strip(etree.tostring(st, encoding='unicode'))[:900])

num = etree.fromstring(z.read('word/numbering.xml'))
abstract = {a.get(q('abstractNumId')): a for a in num.findall(q('abstractNum'))}
for nid in sys.argv[3].split(','):
    for n in num.findall(q('num')):
        if n.get(q('numId')) == nid:
            aid = n.find(q('abstractNumId')).get(q('val'))
            a = abstract[aid]
            lv = [(l.get(q('ilvl')), l.find(q('numFmt')).get(q('val')), l.find(q('lvlText')).get(q('val')),
                   strip(etree.tostring(l.find(q('pPr')), encoding='unicode'))[:200] if l.find(q('pPr')) is not None else '',
                   strip(etree.tostring(l.find(q('rPr')), encoding='unicode'))[:200] if l.find(q('rPr')) is not None else '')
                  for l in a.findall(q('lvl'))[:3]]
            print(f'--- numId {nid} -> abstract {aid}:')
            for x in lv:
                print('     ', x)

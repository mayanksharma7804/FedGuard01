"""Print the raw XML (namespaces stripped, run text shortened) of selected top-level body children of a .docx.

usage: python docx_showxml.py <file.docx> <max_chars> <index> [<index> ...]
"""
import re
import sys
import zipfile

from lxml import etree

W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
root = etree.fromstring(zipfile.ZipFile(sys.argv[1]).read('word/document.xml'))
kids = list(root.find('{%s}body' % W))
limit = int(sys.argv[2])
for a in sys.argv[3:]:
    s = etree.tostring(kids[int(a)], encoding='unicode')
    s = re.sub(r' xmlns(:\w+)?="[^"]*"', '', s)
    s = re.sub(r'(<w:t(?: [^>]*)?>)([^<]{40})[^<]*(</w:t>)', r'\1\2...\3', s)
    s = re.sub(r' w:rsid\w*="[^"]*"| w14:\w+="[^"]*"', '', s)
    print(f'===== [{a}] ({len(s)} chars)')
    print(s[:limit])

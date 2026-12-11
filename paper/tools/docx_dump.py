"""Dump a .docx body as readable text: one line per paragraph or table row, with index and style.

usage: python docx_dump.py <document.xml or .docx> <out.txt>
"""
import sys
import zipfile
import xml.etree.ElementTree as ET

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'


def load(path):
    if path.lower().endswith('.docx'):
        return ET.fromstring(zipfile.ZipFile(path).read('word/document.xml'))
    return ET.parse(path).getroot()


def para_text(p):
    parts = []
    for el in p.iter():
        if el.tag == W + 't':
            parts.append(el.text or '')
        elif el.tag == W + 'tab':
            parts.append('\t')
        elif el.tag == W + 'br':
            parts.append(' / ')
        elif el.tag.endswith('}drawing') or el.tag.endswith('}pict') or el.tag.endswith('}object'):
            parts.append('[IMAGE]')
        elif el.tag.endswith('}oMath'):
            parts.append('[MATH]')
    return ''.join(parts)


def style(p):
    ppr = p.find(W + 'pPr')
    if ppr is None:
        return ''
    s = ppr.find(W + 'pStyle')
    st = s.get(W + 'val') if s is not None else ''
    if ppr.find(W + 'numPr') is not None:
        st += '+num'
    if ppr.find(W + 'sectPr') is not None:
        st += '+SECTION-BREAK'
    return st


def main():
    root = load(sys.argv[1])
    body = root.find(W + 'body')
    with open(sys.argv[2], 'w', encoding='utf-8') as out:
        for i, child in enumerate(body):
            if child.tag == W + 'p':
                out.write(f'[{i}] <{style(child)}> {para_text(child)}\n')
            elif child.tag == W + 'tbl':
                out.write(f'[{i}] <TABLE>\n')
                for tr in child.findall(W + 'tr'):
                    cells = [' '.join(para_text(p) for p in tc.iter(W + 'p')) for tc in tr.findall(W + 'tc')]
                    out.write('    | ' + ' | '.join(cells) + '\n')
                out.write('    </TABLE>\n')
            elif child.tag == W + 'sectPr':
                out.write(f'[{i}] <sectPr>\n')


if __name__ == '__main__':
    main()

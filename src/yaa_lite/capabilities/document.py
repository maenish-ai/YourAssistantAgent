"""Plain text to minimal macro-free WordprocessingML, entirely offline."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from unicodedata import bidirectional
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

from .delivery import publish

_W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
_TYPES = b"""<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>"""
_RELS = b"""<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""


def document_bytes(text: str) -> bytes:
    if (type(text) is not str or len(text) > 20000 or not text.strip()
            or any((ord(c) < 32 and c not in '\t\r\n') or c in '\ufffe\uffff'
                   or 0xd800 <= ord(c) <= 0xdfff for c in text)):
        raise ValueError('Invalid document text')
    root = ET.Element('w:document', {'xmlns:w': _W})
    body = ET.SubElement(root, 'w:body')
    for line in text.replace('\r\n', '\n').replace('\r', '\n').split('\n'):
        paragraph = ET.SubElement(body, 'w:p')
        direction = next((bidirectional(c) for c in line if bidirectional(c) in ('L', 'R', 'AL')), 'L')
        if direction != 'L':
            ET.SubElement(ET.SubElement(paragraph, 'w:pPr'), 'w:bidi')
        run = ET.SubElement(paragraph, 'w:r')
        for index, segment in enumerate(line.split('\t')):
            if index:
                ET.SubElement(run, 'w:tab')
            ET.SubElement(run, 'w:t', {'xml:space': 'preserve'}).text = segment
    output = BytesIO()
    with ZipFile(output, 'w', compression=ZIP_DEFLATED) as package:
        package.writestr('[Content_Types].xml', _TYPES)
        package.writestr('_rels/.rels', _RELS)
        package.writestr('word/document.xml', ET.tostring(root, encoding='utf-8', xml_declaration=True))
    return output.getvalue()


def save_document(text: str, directory: Path, *, current) -> tuple[Path, str]:
    data = document_bytes(text)
    path = publish(data, directory, kind='document', current=current)
    return path, sha256(data).hexdigest()

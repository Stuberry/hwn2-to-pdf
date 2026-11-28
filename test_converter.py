import json
import sqlite3
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from pypdf import PdfReader

from app import convert


def sample_notebook(path):
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / 'sample.db'
        db = sqlite3.connect(db_path)
        db.executescript('''
            CREATE TABLE page(id, deleted);
            CREATE TABLE layer(id, deleted, visible, z_index);
            CREATE TABLE content(page_id, layer_id, resource_id, bbox_left,
                                 bbox_top, deleted, created_at);
            CREATE TABLE resources(id, resource_format, inline_payload);
            INSERT INTO page VALUES (1, 0);
            INSERT INTO layer VALUES (1, 0, 1, 0);
            INSERT INTO content VALUES (1, 1, 1, 0, 0, 0, 0);
        ''')
        def point(x, pressure):
            payload = struct.pack('<BfBfBf', 21, x, 29, 5, 45, pressure)
            return bytes([34, len(payload)]) + payload
        stroke = struct.pack('<BBBf', 8, 4, 21, 6) + point(5, .15) + point(20, .8)
        db.execute('INSERT INTO resources VALUES (1, 1, ?)', (stroke,))
        db.commit()
        db.close()
        data = db_path.read_bytes()
    manifest = json.dumps({'generation': 1, 'db': {'offset': 4096,
                           'logicalSize': len(data), 'checksum': zlib.crc32(data)}}).encode()
    header = bytearray(4096)
    header[:8] = b'NBN2\0\0\0\2'
    struct.pack_into('>4sQQI', header, 64, b'SBLK', 1, 4096 + len(data), len(manifest))
    path.write_bytes(header + data + manifest)


class ConversionTest(unittest.TestCase):
    def test_vector_and_unique_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / '测试 空格.hwn2'
            sample_notebook(source)
            original = source.read_bytes()
            first, second = convert(source), convert(source)
            self.assertEqual(second.name, '测试 空格 (2).pdf')
            self.assertEqual(source.read_bytes(), original)
            self.assertEqual(first.read_bytes(), second.read_bytes())
            page = PdfReader(first).pages[0]
            data = page.get_contents().get_data()
            self.assertIn(b'5.83 5.00 m', data)
            self.assertIn(b'22.49 5.00 m', data)
            self.assertNotIn('/XObject', page['/Resources'])
            with self.assertRaises(FileExistsError):
                convert(source, first)

    def test_invalid_container(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'bad.hwn2'
            source.write_bytes(b'invalid')
            with self.assertRaises(ValueError):
                convert(source)
            self.assertFalse(source.with_suffix('.pdf').exists())


if __name__ == '__main__':
    unittest.main()

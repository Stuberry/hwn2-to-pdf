"""读取掌阅 NBN2 v2 笔记容器。"""

import json
import sqlite3
import struct
import zlib


def open_notebook(path):
    with path.open('rb') as stream:
        header = stream.read(4096)
        if header[:8] != b'NBN2\0\0\0\2':
            raise ValueError('不是本脚本支持的 NBN2 v2 容器')
        candidates = []
        for slot in (64, 192):
            magic, generation, offset, size = struct.unpack_from('>4sQQI', header, slot)
            if magic != b'SBLK' or not 0 < size <= 1024 * 1024:
                continue
            stream.seek(offset)
            try:
                manifest = json.loads(stream.read(size))
                db = manifest['db']
                if manifest['generation'] != generation:
                    continue
                stream.seek(db['offset'])
                data = stream.read(db['logicalSize'])
                if data.startswith(b'SQLite format 3\0') and zlib.crc32(data) == db['checksum']:
                    candidates.append((generation, data))
            except (KeyError, ValueError):
                continue
    if not candidates:
        raise ValueError('没有找到校验通过的内嵌数据库')
    data = bytearray(max(candidates, key=lambda item: item[0])[1])
    # 只改内存副本的日志模式标记，以便 SQLite 直接装载数据库。
    data[18:20] = b'\1\1'
    db = sqlite3.connect(':memory:')
    db.deserialize(data)
    db.execute('PRAGMA trusted_schema=OFF')
    db.execute('PRAGMA query_only=ON')
    return db


def protobuf_fields(data):
    i = 0

    def varint():
        nonlocal i
        value = 0
        for shift in range(0, 70, 7):
            code = data[i]
            i += 1
            value |= (code & 127) << shift
            if code < 128:
                return value
        raise ValueError('无效的变长整数')

    while i < len(data):
        field, wire = divmod(varint(), 8)
        if wire == 0:
            value = varint()
        elif wire == 2:
            size = varint()
            value = data[i:i + size]
            i += size
            if len(value) != size:
                raise ValueError('笔迹字段已截断')
        elif wire == 5:
            value = struct.unpack_from('<f', data, i)[0]
            i += 4
        else:
            raise ValueError(f'暂不支持的笔迹字段编码：{wire}')
        yield field, value


def load_strokes(db):
    if db.execute('SELECT count(*) FROM page WHERE deleted=0').fetchone()[0] != 1:
        raise ValueError('这个阅读版转换器目前仅支持单画布')
    for left, top, fmt, payload in db.execute('''
        SELECT c.bbox_left, c.bbox_top, r.resource_format, r.inline_payload
        FROM content c JOIN layer l ON l.id=c.layer_id
        JOIN page p ON p.id=c.page_id JOIN resources r ON r.id=c.resource_id
        WHERE c.deleted=0 AND l.deleted=0 AND l.visible!=0 AND p.deleted=0
        ORDER BY l.z_index, c.created_at, c.rowid
    '''):
        if fmt != 1 or payload is None:
            raise ValueError(f'暂不支持的笔记资源类型：{fmt}')
        points = []
        width, argb, pen = 4, 0xff000000, None
        for field, value in protobuf_fields(payload):
            if field == 1:
                pen = value
            elif field == 2:
                width = value
            elif field == 3:
                argb = value & 0xffffffff
            elif field == 4:
                point = dict(protobuf_fields(value))
                points.append((left + point.get(2, 0), top + point.get(3, 0), point.get(5, .5)))
        if not points or pen != 4 or (argb >> 24) != 255:
            raise ValueError('发现当前转换器未验证的笔型、透明色或空笔迹')
        yield points, width, argb & 0xffffff

"""Build a Windows release archive and its SHA-256 checksum."""

import hashlib
import sys
import zipfile
from importlib.metadata import distribution
from pathlib import Path


def package():
    root = Path(__file__).resolve().parent
    assets = root / 'release-assets'
    assets.mkdir(exist_ok=True)
    archive = assets / 'HWN2-to-PDF-Windows-x64.zip'
    exe = root / 'dist' / 'HWN2-to-PDF.exe'
    notices = root / 'third-party'
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as bundle:
        bundle.write(exe, exe.name)
        bundle.write(root / 'README.md', 'README.md')
        bundle.write(Path(sys.base_prefix) / 'LICENSE.txt', 'third-party/CPython.txt')
        for package_name in ('pypdf', 'PyInstaller'):
            dist = distribution(package_name)
            for item in dist.files or ():
                if 'licenses' in item.parts:
                    bundle.write(dist.locate_file(item), f'third-party/{package_name}/{item.name}')
        for notice in sorted(notices.glob('*.txt')):
            bundle.write(notice, f'third-party/{notice.name}')
    with archive.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    archive.with_name(archive.name + '.sha256').write_text(f'{digest}  {archive.name}\n', encoding='ascii')
    print(archive)


if __name__ == '__main__':
    package()

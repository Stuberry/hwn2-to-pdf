"""HWN2 to PDF：本地转换和 Windows 图形界面。"""

import argparse
import ctypes
import os
import sys
import threading
from pathlib import Path

from converter import render

VERSION = '1.0.0'
NAME = 'HWN2 to PDF'
PROGID = 'HWN2ToPDF.Notebook'


def convert(source, dest=None):
    if source.suffix.lower() != '.hwn2':
        raise ValueError('请选择 .hwn2 笔记文件。')
    if dest is not None:
        if dest.suffix.lower() != '.pdf':
            raise ValueError('输出文件名必须以 .pdf 结尾。')
        render(source, dest)
        return dest
    for n in range(1, 10001):
        suffix = '' if n == 1 else f' ({n})'
        target = source.with_name(f'{source.stem}{suffix}.pdf')
        if not target.exists():
            try:
                render(source, target)
            except FileExistsError:
                continue
            return target
    raise ValueError('同名输出太多，请整理输出目录后重试。')


def set_registry(path, name, value, kind=None):
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, path) as key:
        winreg.SetValueEx(key, name, 0, winreg.REG_SZ if kind is None else kind, value)


def default_command():
    from ctypes import wintypes

    query = ctypes.windll.shlwapi.AssocQueryStringW
    query.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.LPCWSTR,
                      wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    count = wintypes.DWORD(32768)
    result = ctypes.create_unicode_buffer(count.value)
    return result.value if query(0, 1, '.hwn2', 'open', result, ctypes.byref(count)) == 0 else ''


def register(exe, settings=True):
    import winreg

    classes = 'Software\\Classes\\'
    capabilities = r'Software\HWN2ToPDF\Capabilities'
    command = f'"{exe}" "%1"'
    set_registry(classes + PROGID, '', '掌阅手写笔记（转换为 PDF）')
    set_registry(classes + PROGID + r'\shell\open\command', '', command)
    set_registry(classes + PROGID + r'\DefaultIcon', '', f'"{exe}",0')
    set_registry(classes + r'.hwn2\OpenWithProgids', PROGID, b'', winreg.REG_NONE)
    set_registry(capabilities, 'ApplicationName', NAME)
    set_registry(capabilities, 'ApplicationDescription', '将掌阅 HWN2 笔记转换为压感矢量 PDF')
    set_registry(capabilities + r'\FileAssociations', '.hwn2', PROGID)
    set_registry(r'Software\RegisteredApplications', 'HWN2ToPDF', capabilities)
    # 保留已注册的扩展名默认值及 Windows 用户选择；仅在没有关联时设为回退处理程序。
    try:
        current = winreg.QueryValue(winreg.HKEY_CLASSES_ROOT, '.hwn2')
    except FileNotFoundError:
        current = ''
    if not current:
        set_registry(classes + '.hwn2', '', PROGID)
    ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)
    active = default_command().casefold() == command.casefold()
    if settings and not active:
        os.startfile('ms-settings:defaultapps?registeredAppUser=HWN2ToPDF')
    return active


def install(settings=True):
    import shutil
    import tempfile

    if not getattr(sys, 'frozen', False):
        raise RuntimeError('请先构建 Windows EXE，再执行安装。')
    folder = Path(os.environ['LOCALAPPDATA']) / 'Programs' / 'HWN2 to PDF'
    folder.mkdir(parents=True, exist_ok=True)
    exe = folder / 'HWN2-to-PDF.exe'
    if Path(sys.executable).resolve() != exe.resolve():
        fd, temp = tempfile.mkstemp(dir=folder, suffix='.tmp')
        os.close(fd)
        try:
            shutil.copyfile(sys.executable, temp)
            os.replace(temp, exe)
        finally:
            Path(temp).unlink(missing_ok=True)
    return exe, register(exe, settings)


def gui(source=None):
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    root = tk.Tk()
    root.title(NAME)
    root.resizable(False, False)
    item = ttk.Frame(root, padding=22)
    item.grid()
    status = tk.StringVar(value='选择掌阅 .hwn2 笔记，转换为压感矢量 PDF。')
    ttk.Label(item, textvariable=status, width=53, wraplength=480).grid(row=0, column=0, columnspan=2, pady=(0, 14))
    progress = ttk.Progressbar(item, mode='indeterminate')
    progress.grid(row=1, column=0, columnspan=2, sticky='ew', pady=(0, 12))

    def finished(dest, error):
        progress.stop()
        choose.state(['!disabled'])
        setup.state(['!disabled'])
        root.protocol('WM_DELETE_WINDOW', root.destroy)
        if error:
            status.set('转换失败。原笔记未修改。')
            messagebox.showerror(NAME, error, parent=root)
            return
        status.set(f'已生成：{dest.name}')
        try:
            os.startfile(dest)
        except OSError as exc:
            messagebox.showinfo(NAME, f'已保存到：\n{dest}\n\n自动打开失败：{exc}', parent=root)
        if source is not None:
            root.destroy()

    def start(path):
        status.set(f'正在转换：{path.name}\n长笔记可能需要一些时间。')
        choose.state(['disabled'])
        setup.state(['disabled'])
        root.protocol('WM_DELETE_WINDOW', lambda: None)
        progress.start(20)

        def work():
            try:
                dest = convert(path)
            except Exception as exc:
                root.after(0, finished, None, str(exc))
            else:
                root.after(0, finished, dest, None)

        threading.Thread(target=work, daemon=True).start()

    def select():
        path = filedialog.askopenfilename(parent=root, filetypes=[('掌阅手写笔记', '*.hwn2')])
        if path:
            start(Path(path))

    def associate():
        try:
            _, active = install()
            status.set('已设为 .hwn2 的打开方式。' if active else '应用已注册。请在 Windows 默认应用中选中 HWN2 to PDF。')
        except Exception as exc:
            messagebox.showerror(NAME, str(exc), parent=root)

    choose = ttk.Button(item, text='选择并转换', command=select)
    choose.grid(row=2, column=0, padx=5)
    setup = ttk.Button(item, text='安装并设置打开方式', command=associate)
    setup.grid(row=2, column=1, padx=5)
    if not getattr(sys, 'frozen', False):
        setup.state(['disabled'])
    if source is not None:
        root.after(100, start, source)
    root.mainloop()


def main():
    parser = argparse.ArgumentParser(description=__doc__, prog='HWN2-to-PDF')
    parser.add_argument('input', nargs='?', type=Path)
    parser.add_argument('-o', '--output', type=Path)
    parser.add_argument('--no-open', action='store_true', help='只转换，不打开阅读器')
    parser.add_argument('--install', action='store_true', help='为当前 Windows 用户安装和注册')
    parser.add_argument('--no-settings', action='store_true', help='安装后不打开 Windows 设置')
    parser.add_argument('--version', action='version', version=VERSION)
    args = parser.parse_args()
    if args.install:
        install(not args.no_settings)
    elif args.output or args.no_open or os.name != 'nt':
        if args.input is None:
            parser.error('请输入 .hwn2 文件路径')
        dest = convert(args.input, args.output)
        if sys.stdout:
            print(dest)
        if not args.no_open and os.name == 'nt':
            os.startfile(dest)
    else:
        gui(args.input)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        if sys.stderr:
            print(str(exc), file=sys.stderr)
        elif '--no-open' not in sys.argv and '--no-settings' not in sys.argv:
            ctypes.windll.user32.MessageBoxW(None, str(exc), NAME, 0x10)
        raise SystemExit(1)

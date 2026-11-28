# HWN2 to PDF

离线将掌阅 `.hwn2` 手写笔记转换为变线宽矢量 PDF。支持已验证的 Smart X3 Pro 无界笔记（NBN2 v2、单画布、实色手写笔迹）。

## Windows 使用

1. 从 GitHub Releases 下载 Windows x64 压缩包并解压，运行 `HWN2-to-PDF.exe`。无需安装 Python。程序未签名，请仅从可信来源获取。
2. 点击「选择并转换」，生成的 PDF 会保存到原笔记所在目录，并自动用系统 PDF 阅读器打开。已有同名文件时自动加编号，原笔记不会改动。
3. 点击「安装并设置打开方式」可为当前用户注册 `.hwn2` 关联。若 Windows 打开默认应用设置，选择 `HWN2 to PDF`。之后双击笔记即可转换。安装位置为 `%LOCALAPPDATA%\Programs\HWN2 to PDF`，无需管理员权限。移除前可先在系统设置中改回所需的打开方式。

## 转换范围

输出是一张保留画布布局的自定义大页面，可在阅读器中放大查看。工具用笔迹采样点的压力近似重建线宽，掌阅原笔刷的专有映射未验证。不支持多画布、图片、录音、未验证笔型；输出没有可搜索的文字层。请保留原始 `.hwn2` 以便继续编辑。此项目与掌阅无官方关联。

## 源码运行与打包

使用 Windows x64 与 Python 3.14：

```powershell
python -m pip install -r requirements-build.txt
python -m unittest -v
python app.py "笔记.hwn2" --no-open
python -m PyInstaller --noconfirm --onefile --windowed --noupx --exclude-module numpy --exclude-module PIL --name HWN2-to-PDF app.py
```

程序位于 `dist/`。本地源码归档展开后可作为新 GitHub 仓库的根目录；Actions 可手动构建，也会在推送 `v*` 标签时构建并创建草稿 Release。发布前复核草稿和资产。测试使用合成笔迹，不需要私人笔记。

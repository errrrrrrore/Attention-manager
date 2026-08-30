# 🎯 AttentionManager 注意力管理软件

一款个人使用的注意力管理软件，包含 **番茄钟** 与 **B站视频收藏** 两大独立模块，并附带 **系统监测** 面板。基于 Flask + SQLite 构建，数据全程保存在本地，无需数据库服务。

## 📥 直接下载使用（免 Python 环境）

Windows 用户无需安装 Python，直接在 **GitHub Releases** 下载打包好的版本即可运行：

1. 前往 **[Releases](https://github.com/errrrrrrore/Attention-manager/releases)** 页面
2. 在最新版本（v1.1.0 及以上）的 Assets 中下载 `AttentionManager-v1.1.0-win64.zip`
3. 解压后双击 `AttentionManager/AttentionManager.exe` 即可打开应用

> - 打包版为免安装的绿色软件（Extract-and-Run），首次启动会在 exe 旁自动生成空的 `data/app.db`。
> - 支持系统：Windows 10 / 11（64 位）。

## ✨ 主要功能

- **🍅 番茄钟**
  - 任务管理：添加 / 完成 / 删除，累计番茄数
  - 专注计时：开始 / 暂停 / 结束，倒计时显示
  - 到点提醒：浏览器弹窗 + Web Audio 提示音
- **🔍 B站视频搜索**
  - 关键词搜索 B 站视频，分页加载更多
  - 当前页内嵌播放器直接观看（无需跳转浏览器）
  - 搜索历史记录（本地保存最近 10 条）
- **⭐ 收藏夹分类**
  - 收藏 / 取消收藏，收藏夹新建、重命名、删除、移动
  - 排序（最近 / 最早 / 标题 / 时长）与夹内搜索
- **📊 系统监测**
  - 应用进程资源占用（CPU / 内存 / 线程 / IO）
  - 整机资源（CPU / 内存 / 磁盘 / 网络）
  - 请求统计与 P95 / P99 响应耗时

## 🚀 运行方式

### 开发模式（浏览器访问）

```bash
pip install -r requirements.txt
python app.py
```

启动后浏览器打开 http://127.0.0.1:5000 即可。

### 桌面模式（免浏览器）

桌面模式通过 `launcher.py` 启动，使用 `pywebview` 打开应用窗口：

```bash
python launcher.py
```

> 普通用户请直接使用上方「📥 直接下载使用」提供的打包版 exe，无需 Python 环境；此命令仅供开发调试使用。

## 📦 打包方法

使用 PyInstaller 打包为免安装的 Windows 桌面应用：

```bash
pip install -r requirements.txt
pyinstaller app.spec
```

产物位于 `dist/AttentionManager/`，其中 `AttentionManager.exe` 双击即可运行。打包后不会附带数据库，首次启动会在 exe 旁自动生成空的 `data/app.db`。

### 发布到 GitHub（发布给他人下载）

```bash
# 1. 压缩打包产物（不含数据库）
Compress-Archive -Path "dist\AttentionManager\*" -DestinationPath "dist\AttentionManager-v1.1.0-win64.zip" -Force

# 2. 创建 Git 标签并推送
git tag v1.1.0
git push origin v1.1.0

# 3. 在 GitHub 网页端（或 gh CLI）基于该 tag 创建 Release，
#    并把上面的 zip 作为 Assets 上传（超 2GB 的文件建议改用后端的自动构建）
```

> 建议在 GitHub Actions 中配置自动构建 + 自动发布 Release，方便每次发版自动生成下载包（本仓库暂未配置，可后续添加）。

## 🧾 依赖说明

- Python **3.7+**
- 核心依赖见 [requirements.txt](requirements.txt)：
  - Flask（后端）
  - bilibili-api-python（B站搜索）
  - psutil（系统监测）
  - pywebview（桌面窗口）
  - pyinstaller（打包）

## 📷 界面截图

> 截图占位：将界面截图放入 `docs/screenshot.png` 后替换下面一行即可。

<!-- 截图占位：
![界面截图](docs/screenshot.png)
-->

## 📁 目录结构

```
p1/
├── app.py                # Flask 入口
├── launcher.py           # 桌面启动器（Flask + pywebview）
├── db.py                 # SQLite 数据库初始化与工具
├── app.spec              # PyInstaller 打包配置
├── requirements.txt      # 依赖清单
├── pomodoro/             # 番茄钟模块
├── video/                # 视频搜索 / 收藏模块
├── monitor/              # 系统监测模块
├── templates/            # HTML 模板
├── static/               # CSS / JS
└── data/app.db           # 本地数据库（自动生成，勿上传）
```
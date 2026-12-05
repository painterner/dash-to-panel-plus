# Dash to Panel Plus

为当前 GNOME 42 / Dash to Panel v56 增加四类功能的配套扩展。原插件源码与系统收藏不被覆盖。

## 功能

- **窗口标签**：VS Code、Insiders、VSCodium、CWC 自动提取项目名；浏览器显示当前页面标题，终端显示当前活动标签页提供的窗口标题（路径标题取末级目录名）。图标底部居中的彩色标签按图标宽度自动显示，中英文均以实际渲染宽度为准，超长时显示省略号，不撑宽图标。背景无额外内边距，与底边保持 4px 间距，悬停查看完整名称。按应用与标题关键词设置持久规则，也可在窗口右键菜单中临时指定标签和颜色。
- **工作区收藏与排序**：每个工作区编号拥有独立收藏；初始继承系统收藏，允许显式清空。增删、拖动和设置界面排序只影响该工作区。配置也会反映到 GNOME 概览里的收藏，保证两个入口一致；系统 `favorite-apps` 原始列表不被覆盖。应用顺序跨登录保存，同一应用的具体窗口顺序保存到本次会话结束。
- **窗口菜单与脚本**：图标右键 →「窗口与工作区」，移动选中窗口、修改窗口标记、重置当前工作区配置、运行自定义脚本、打开设置。
- **应用别名**：完整匹配窗口 WM_CLASS / 实例名 / 应用 ID，不区分大小写，映射到已安装的桌面应用。默认提供 `x-terminal-emulator → terminator.desktop`。不修改系统启动命令。

四类功能可分别关闭。所有新增配置保存在独立的 `org.gnome.shell.extensions.dash-to-panel-plus` schema 下。

## 安装与回退

```bash
git clone https://github.com/painterner/dash-to-panel-plus.git
cd dash-to-panel-plus
/usr/bin/python3 scripts/install.py
```

安装包在 `dist/`，安装前备份在 `~/.local/state/dash-to-panel-plus/`。
GNOME 42 首次安装新扩展通常需要**注销再登录**才能发现；安装器会输出实际状态，不会自动注销桌面。
之后可在扩展管理器中看到「Dash to Panel Plus」，或打开设置：

```bash
gnome-extensions prefs dash-to-panel-plus@ka.local
```

关闭增强版、回到原来的 Dash to Panel：

```bash
/usr/bin/python3 scripts/disable.py
```

基础 Dash to Panel 必须启用。基础插件停用时增强功能会解除接入；重新启用后自动接回。
当前适配固定为 GNOME 42 / Dash to Panel v56，升级这两者前需要重新验证内部接口。

## 使用说明

设置界面有「窗口标记」「工作区」「右键与脚本」「应用识别」四页。

工作区配置绑定**编号**，动态工作区删除后其配置仍保留在原编号；适合固定使用 1、2、3 等编号的习惯。
未单独配置的工作区跟随系统收藏。点击「复制系统收藏」会创建一个独立副本；恢复默认则重新继承系统收藏。
任务栏需要保持“不合并窗口”，才能给每个窗口显示独立角标；现有 Dock 布局、窗口分组和隔离开关仍由基础插件管理。
工作区隔离控制任务栏显示哪些窗口，不接管 Chrome 三点菜单或 Ctrl+N / Ctrl+T；本扩展也不强制浏览器的新窗口或标签页落到当前工作区。新标签页属于浏览器窗口，由 Chrome 决定目标窗口。
手动修改的单窗口标签会随该窗口关闭而消失；要长期记住项目标记，请使用标题规则。

浏览器和终端按桌面应用的 `WebBrowser` / `TerminalEmulator` 分类识别；切换标签页时跟随窗口标题更新。终端内部的自定义标签名需由终端同步到窗口标题，才能被任务栏读取。CWC 的窗口标题需包含工作区名称，例如 `my-project — Codex Workspace Chat`；旧版固定标题无法区分项目。

脚本列表初始为空，程序必须使用绝对路径；每行一个参数。支持 `{title}`、`{appId}`、`{workspace}`、`{windowId}`、`{label}`。
替换后的内容始终保持为一个参数，不进行 Shell 拼接。脚本也可读取 `DTPP_TITLE`、`DTPP_APPID`、`DTPP_WORKSPACE`、`DTPP_WINDOWID`、`DTPP_LABEL` 环境变量。脚本异步运行，输出不进入桌面主循环，失败会显示通知。运行脚本只由用户点击触发。

## 开发与验证

Chrome 新建操作无响应时，可在当前桌面用户的终端运行只读诊断。输出包含扩展状态、工作区隔离设置、启动动作、进程、资源和相关错误计数：

```bash
/usr/bin/python3 scripts/diagnose-chrome.py --since '30 minutes ago'
```

Chrome 的任务栏「New Window」如果显示 Profile 选择页，选定后可能只激活原有窗口。可安装用户级启动项修正：

```bash
/usr/bin/python3 scripts/install-chrome-window-fix.py
```

此修正为 New Window 提供一个个人资料选择框，随后用 `--profile-directory` 和 `--new-window` 启动，并传递启动时的工作区信息。它只替换 `~/.local/share/applications/google-chrome.desktop` 中的 `new-window` 动作，不更改普通 Chrome 入口、无痕窗口动作、浏览器设置或系统文件。关闭再打开任务栏右键菜单即可使用。原启动项备份位于 `~/.local/state/dash-to-panel-plus/chrome-window-fix/`。

```bash
# 恢复安装前的启动项
/usr/bin/python3 scripts/install-chrome-window-fix.py --restore
# 验证启动项和参数
/usr/bin/python3 tests/chrome-window-fix.py
# 在已启动的独立测试浏览器中验证窗口、工作区和选择框
/usr/bin/python3 tests/chrome-window-fix.py --workspace-state "$XDG_RUNTIME_DIR/browser-automate-workspace/launch.json"
```

```bash
node tests/model.test.cjs
glib-compile-schemas --strict extension/schemas
mkdir -p test-output
GSETTINGS_BACKEND=memory GDK_BACKEND=x11 xvfb-run -a gjs -I extension tests/prefs-smoke.js "$PWD"
/usr/bin/python3 tests/integration.py
/usr/bin//usr/bin/python3 scripts/build.py
```

集成测试在独立 D-Bus、Wayland 运行目录和 dconf 配置中启动无头 GNOME，验证实际图标、角标、工作区收藏、别名、菜单移动、脚本参数以及停用和重新启用。日志与结果在 `test-output/`。

`model.js` 管数据校验和纯逻辑，`controller.js` 管运行期接入与清理，`settingsUi.js` 管原生 GTK / Libadwaita 设置。扩展不导出远程执行接口；所有安装与关闭脚本只操作它自己的扩展 ID。

## 许可证与来源

GPL-2.0-or-later。Dash to Panel 原项目：https://github.com/home-sweet-gnome/dash-to-panel
本项目为独立配套扩展，不是原项目的官方发行版。基于本机安装的 v56 接口进行适配。

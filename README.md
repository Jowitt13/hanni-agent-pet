<div align="center">

# Hanni Agent Pet

**可独立悬浮在电脑桌面，也可联动各种 AI Coding Agent 的 19 态 Q 版 Hanni 桌宠**

支持 **Windows / macOS / Linux 桌面宠物** · **Google Antigravity** · **Claude Code** · **OpenAI Codex** · **Cursor** · **Gemini CLI** · **OpenCode** · **通用 MCP Server** · **网页 / OBS 透明挂件**

[English README](README.en.md)

<br />

<img src="assets/preview/hanni_demo.gif" alt="Hanni Agent Pet Animated Demo" width="820" />

<br />

<img src="assets/preview/hanni_preview.png" alt="Hanni Agent Pet 19-State Preview" width="820" />

<br />

<sub>Q 版 Hanni 形象原作：X（Twitter）博主 <a href="https://x.com/_bunnymate_"><code>@_bunnymate_</code></a></sub>

</div>

---

## 特性一览

- **19 种多帧精灵图动画（Sprite Sheet）**：包含呼吸眨眼、转身看背面、打字敲代码、思考气泡、雀跃跳跃、开心爱心、听歌摇摆、受惊颤抖、熟睡 `Zzz`、伸懒腰醒来、左右戳一戳、连点 4 下挠痒痒、悬空拖拽摇摆等。
- **整体脚底轴心防分离**：采用整体角色脚底中心 pivot 变形，大幅度歪头、压扁、跳跃时头和身体始终完整相连，不会断层。
- **高清 4× 精灵图 + 自适应气泡图标**：单帧 `152×144 px`，`body` 彩色层与 `ink` 图标遮罩层分离，自动适配深色 / 浅色壁纸与主题。
- **独立电脑桌宠（极简依赖）**：仅需 Python 3.10+ 与 `Pillow`，无边框透明置顶，支持拖拽、右键菜单调大小（`0.75x ~ 2.0x`）、桌面散步模式、自动休眠与实时状态气泡。
- **多 Agent 通用接入**：内置本地环回 HTTP 桥接（`127.0.0.1:47621`）+ 状态文件监听（`~/.hanni-agent-pet/state.json`）+ 零依赖 **MCP Server**，任何支持 Hook、Shell 或 MCP 的 Agent 都能驱动它。
- **也能一键换成你自己的 Q 版角色**：附带 `tools/build_sprites.py` 生成脚本，换任意 Q 版正反面图即可生成全套 19 态动画。

---

## 一、直接作为电脑桌面宠物运行（最快）

### 1. 克隆或下载仓库
```bash
git clone https://github.com/Jowitt13/hanni-agent-pet.git
cd hanni-agent-pet
```

### 2. 启动桌宠
- **Windows**：直接双击 `desktop/launch_windows.bat`（首次会自动 `pip install --user Pillow`，并静默启动无黑框；也可以双击 `desktop/launch_windows_silent.vbs`）。
- **macOS / Linux**：
  ```bash
  chmod +x desktop/launch_unix.sh
  ./desktop/launch_unix.sh
  ```
- **手动命令（支持自定义参数）**：
  ```bash
  pip install Pillow
  python desktop/hanni_pet.py --scale 1.25 --theme dark-bg
  # 查看所有参数
  python desktop/hanni_pet.py --help
  ```

### 3. 鼠标互动与右键菜单
| 操作 | 效果 |
| :--- | :--- |
| 单击左侧 / 右侧 | 戳一戳卖萌歪头（`poke-left` / `poke-right`） |
| 连续快速点击 4 下 | 挠痒痒狂喜跳舞 + 冒爱心（`tickle`） |
| 按住左键拖动 | 提起悬空摆动，松手记住新位置（`drag`） |
| 闲置 60 秒 | 自动闭眼打盹 + 飘 `Zzz`（`sleeping`） |
| **右键单击** | 切换任意 19 个动作、循环演示、调大小（`0.75x~2.0x`）、切换图标配色、置顶、开启桌面散步、打开网页/OBS 预览、退出 |

---

## 二、适配各种 AI Agent

启动桌面宠物 `hanni_pet.py` 后，它会自动在本地监听：
- **HTTP Bridge**：`http://127.0.0.1:47621`（仅监听本机环回地址）
- **状态文件兜底**：`~/.hanni-agent-pet/state.json`（沙盒/离线 Hook 也可写入）

> **小技巧**：可以用内置脚本直接生成带**你本机真实绝对路径**的配置，复制即用：
> ```bash
> python tools/print_config.py claude-code
> python tools/print_config.py mcp
> python tools/print_config.py codex
> python tools/print_config.py cursor
> python tools/print_config.py gemini-cli
> python tools/print_config.py antigravity-hooks
> ```

### 1. Google Antigravity（原生输入框桌宠替换）
如果你已安装 [agy-claude-studio](https://github.com/eosglyph/agy-claude-studio) 插件，可以把输入框右上角的 Clawd 小螃蟹直接替换成 Hanni（自动备份原版小螃蟹到 `plugin_data`，升级后可一键重打）：

- **Windows (PowerShell)**：
  ```powershell
  powershell -ExecutionPolicy Bypass -File .\adapters\antigravity\apply.ps1 -Scale 1.6
  # 恢复原版 Clawd：
  powershell -ExecutionPolicy Bypass -File .\adapters\antigravity\restore.ps1
  ```
- **macOS / Linux**：
  ```bash
  bash ./adapters/antigravity/apply.sh --scale 1.6
  # 恢复原版 Clawd：
  bash ./adapters/antigravity/restore.sh
  ```
- 如果你**没装** `agy-claude-studio`，也可以用 `adapters/antigravity/hooks.example.json` 联动独立桌面宠物。

### 2. Claude Code
运行 `python tools/print_config.py claude-code`，将输出的 `hooks` 合并到 `~/.claude/settings.json`（或项目 `.claude/settings.local.json`）：
- 提问 → `thinking`
- 调用 Bash / Shell → `building`；编辑/写文件 → `typing`；读/搜索 → `thinking`
- 工具报错 → `error`
- 压缩上下文 → `compacting`
- 等待确认通知 → `notification`
- 回合完成 → `happy`（开心跳 4.8 秒后回 `idle`）

### 3. OpenAI Codex CLI / App
运行 `python tools/print_config.py codex`，把 `notify = [...]` 加入 `~/.codex/config.toml`（回合完成自动触发 `happy`）。如需实时细粒度控制，配合下方 **MCP Server** 即可。

### 4. Cursor
运行 `python tools/print_config.py cursor`，将内容放入 `~/.cursor/hooks.json` 或 `<项目>/.cursor/hooks.json`。

### 5. Gemini CLI
运行 `python tools/print_config.py gemini-cli`，将 `hooks` 合并到 `~/.gemini/settings.json`。

### 6. OpenCode
复制 `adapters/opencode/hanni-pet.js` 到 `~/.config/opencode/plugins/`（或 `<项目>/.opencode/plugins/`）。

### 7. 通用 MCP Server（零依赖，适配所有 MCP 客户端）
适用于 **Antigravity、Claude Desktop、Claude Code、Cursor、Windsurf、Cline、Roo Code、Cherry Studio、Zed、OpenCode** 等任何支持 stdio MCP 的客户端（需 Node.js 18+，无需 `npm install`）：

运行 `python tools/print_config.py mcp`，复制到你的 `mcp_config.json`。提供 3 个工具：
- `pet_set_state(state, message?, source?, durationSec?)`
- `pet_get_status()`
- `pet_reset()`

### 8. 任意自定义 Agent / Shell / Python HTTP API
任何脚本都可以用 1 行命令驱动 Hanni：
```bash
# HTTP POST
curl -X POST http://127.0.0.1:47621/state \
  -H "Content-Type: application/json" \
  -d '{"state":"thinking","source":"my-agent","message":"正在分析代码..."}'

# 或使用零依赖 CLI 脚本（桌宠未开启时静默退出 0，绝不阻塞 Agent）
python adapters/common/notify_pet.py happy --source my-agent --message "搞定啦！" --duration 5
node adapters/common/notify_pet.mjs typing --source my-agent
```

---

## 三、网页预览 & OBS 录屏/直播透明挂件

运行 `python desktop/hanni_pet.py`（或纯后台模式 `python desktop/hanni_pet.py --headless-server`）后，打开浏览器访问：
- 交互预览页：`http://127.0.0.1:47621/widget`
- **OBS 透明浏览器源**（无控制栏、背景透明、实时同步 Agent 状态）：
  ```text
  http://127.0.0.1:47621/widget?transparent=1&controls=0&scale=1.5&theme=dark
  ```

---

## 四、让 AI 帮你一键安装

直接把本仓库链接发给你的 **Antigravity / Claude Code / Cursor / Codex** 说：
> “帮我克隆 `https://github.com/Jowitt13/hanni-agent-pet`，并帮我配置好桌面宠物和当前 Agent 的联动。”

---

## 五、19 种动作状态一览

| 状态名 | 效果 | 状态名 | 效果 |
| :--- | :--- | :--- | :--- |
| `idle` | 轻呼吸 + 自然眨眼 | `happy` | 开心连跳 + 爱心与星光 |
| `idle-look` | 歪头 + 转身看背面再转回 | `notification` | 弹跳提醒 + `!` |
| `idle-wave` | 雀跃小跳 + 闪烁星星 | `error` | 受惊颤抖 + `> <` + 汗滴与 `!` |
| `idle-laptop` | 抱着迷你笔记本敲字 | `sleeping` | 闭眼打盹 + 上升 `Zzz` |
| `thinking` | 微微漂浮 + `···` 思考点 | `waking` | 伸懒腰眨眼醒来 |
| `typing` | 快速打字 + 屏幕微光 | `poke-left` | 被戳左边向右歪头 + 爱心 |
| `building` | 忙碌弹跳 + 金蓝火花 | `poke-right` | 被戳右边向左歪头 + 爱心 |
| `compacting` | Q 弹压扁再回弹 | `tickle` | 连点挠痒痒摇摆 + 双爱心 |
| `music` | 听歌左右摇摆 + 音符 | `drag` | 提起悬空摆动 |
| `conducting` | 节奏感摇摆 + 音符星光 | | |

---

## 六、换成你自己的 Q 版角色

想换成其他爱豆 / OC / 宠物？准备好纯白底或透明底 Q 版图即可一键生成全套 19 态精灵图（需要 `pip install Pillow numpy`）：

```bash
# 单张正面图（背面自动水平镜像）
python tools/build_sprites.py --front my_char.png --eye-preset none --auto-cutout

# 分别提供正面 + 背面图
python tools/build_sprites.py --front my_front.png --back my_back.png --eye-preset none --auto-cutout

# 左右拼接的正反面设定图
python tools/build_sprites.py --sheet my_front_back.jpg --eye-preset none --auto-cutout
```

---

## 目录结构

```text
hanni-agent-pet/
├── assets/
│   ├── source/          # 透明底正/背面原图
│   ├── sprites/         # 共享 19 态精灵图 PNG + manifest.json
│   └── preview/         # 静态预览图与动态 GIF
├── desktop/             # 跨平台悬浮桌面宠物 + 启动脚本
├── web/                 # 网页预览与 OBS 透明挂件
├── adapters/
│   ├── common/          # 零依赖 Python / Node 通知脚本
│   ├── antigravity/     # agy-claude-studio 替换包 + Hooks 示例
│   ├── claude-code/     # Claude Code Hooks 配置模板
│   ├── codex/           # Codex CLI notify 配置模板
│   ├── cursor/          # Cursor Hooks 配置模板
│   ├── gemini-cli/      # Gemini CLI Hooks 配置模板
│   ├── opencode/        # OpenCode 插件
│   └── mcp/             # 零依赖通用 MCP Server
├── tools/
│   ├── build_sprites.py # 通用 19 态精灵图生成器
│   └── print_config.py  # 自动填入本机绝对路径的配置打印工具
└── tests/               # 自动化测试
```

---

## 协议、致谢与说明

- **Q 版 Hanni 形象原作致谢**：本仓库 `assets/` 中使用的 Q 版 Hanni 形象由 X（Twitter）博主 [`@_bunnymate_`](https://x.com/_bunnymate_) 创作，版权归原作者所有，仅限**个人学习、粉丝同好交流与非商业用途**；如原作者不希望该形象在本仓库中收录，请联系我第一时间移除。如需公开商用或使用其他形象，请移除并用 `tools/build_sprites.py` 替换为你拥有授权的图片。
- **代码协议**：本仓库的**源代码、脚本与适配器**采用 [MIT License](LICENSE) 开源。
- Antigravity 原生替换适配器兼容 [eosglyph/agy-claude-studio](https://github.com/eosglyph/agy-claude-studio)（MIT License）的精灵图协议。

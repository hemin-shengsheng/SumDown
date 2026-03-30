# SumDown

> **项目沉淀总结**（架构、功能清单、合规与扩展）：见 [docs/PROJECT_SUMMARY.md](docs/PROJECT_SUMMARY.md)。  
> **推送到 GitHub**：见 [docs/GITHUB_PUSH.md](docs/GITHUB_PUSH.md)（本地已完成 `git init` 与首次提交）。

轻量「链接解析 + 下载任务」站点：后端封装 [yt-dlp](https://github.com/yt-dlp/yt-dlp)，前端为 Vite + React + Tailwind。仅供学习与您有权访问的内容的个人备份；请遵守各平台服务条款与版权法。

## 已确认的默认选型

- **部署**：支持本机开发与 Docker（适合自有 VPS）。
- **前端**：Vite + React + TypeScript + Tailwind。
- **MVP**：单链接解析/下载为主；另提供**串行**批量解析（最多 10 条），降低封禁风险。

## 环境要求

- Python 3.12+（本机跑后端）
- Node.js 20+（前端；当前工具链使用 **Vite 5 + React 18**，可在 **Node 20.12** 等版本上构建；若升级至 Vite 8 需 Node 20.19+）
- **合并下载与 ffmpeg**：B 站等站点多为「视频轨 + 音频轨」分离，合成一个 MP4 需要 **ffmpeg**（开源音视频工具）。本项目已在 `requirements.txt` 中加入 **`imageio-ffmpeg`**，`pip install -r requirements.txt` 后一般会带上 **Windows 可用的 ffmpeg 可执行文件**，yt-dlp 会自动使用；你仍可自行安装系统 ffmpeg（[官网](https://ffmpeg.org/download.html) / `winget install ffmpeg`）或通过环境变量 **`FFMPEG_LOCATION`** 指定目录。**仅视频 / 仅音频** 下载不经过合并，通常不依赖 ffmpeg。

## 本地开发

### 后端

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**说明**：开发模式下默认把下载缓存写到系统临时目录下的 `sumdown-jobs`，避免写入 `backend/tmp` 时触发热重载、中断合并下载。若必须写到项目内目录，可在 `backend/.env` 设置 `DOWNLOAD_TEMP_ROOT`，此时建议使用 `uvicorn` **不加** `--reload`，或对 tmp 目录配置 `--reload-exclude`。

### 前端

```powershell
cd frontend
npm install
npm run dev
```

浏览器打开 Vite 提示的地址（默认 http://localhost:5173）。前端通过代理或环境变量请求 API（见 `frontend/.env.example`）。

### Docker 仅后端

```powershell
docker compose up --build
```

API：http://localhost:8000 ，健康检查：GET `/health`；下载依赖自检：GET `/api/system/capabilities`（返回 ffmpeg 是否可执行等信息）。

## 环境变量（后端）

| 变量 | 说明 |
|------|------|
| `CORS_ORIGINS` | 逗号分隔的前端源，默认含 localhost:5173 |
| `ALLOWED_URL_HOSTS` | 非空时仅允许这些主机名（逗号分隔），用于收紧可解析域名 |
| `RATE_LIMIT_RESOLVE_PER_MINUTE` | 每 IP 每分钟解析次数上限（需在代码中扩展 Settings 后使用；当前默认值见 `config.py`） |
| `STRIPE_WEBHOOK_SECRET` | 非空时结账占位接口返回 200（仍为占位，未实现真实扣款） |
| `DOWNLOAD_TEMP_ROOT` | 可选。下载任务输出目录；不设置则使用 `%TEMP%\sumdown-jobs`（Linux 为 `gettempdir()/sumdown-jobs`），避免 `reload` 打断下载 |
| `FFMPEG_LOCATION` | 可选。填 **bin 目录** 或 **ffmpeg.exe 完整路径**。未设置时依次尝试：PATH → **WinGet 的 `Gyan.FFmpeg*` 包目录**（自动搜索）→ `imageio-ffmpeg` |
| `YTDLP_SOCKET_TIMEOUT` | 单次网络超时秒数，默认 90 |
| `YTDLP_RETRIES` / `YTDLP_FRAGMENT_RETRIES` / `YTDLP_FILE_ACCESS_RETRIES` | 下载与分片重试次数，提高弱网稳定性 |

## 测试

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
pytest -q
```

### 验收建议（自助）

1. 启动后端与 `npm run dev`，打开首页、工具、免责、定价路由，检查移动端窄屏无横向滚动。
2. `GET http://127.0.0.1:8000/health` 返回 `{"status":"ok"}`。
3. 使用**您有权访问**的公开测试素材链接：解析 → 选择格式 → 创建任务 → 轮询至 `done` → 通过「下载文件」链接触发浏览器下载。
4. 定价页点击「试用结账占位」：未配置 `STRIPE_WEBHOOK_SECRET` 时应看到 501 与说明 JSON。

## 设计系统

生成自 ui-ux-pro-max：`design-system/sumdown/MASTER.md`。

## 免责

本项目不鼓励侵犯版权或违反平台规则；部署者需自行承担合规与账号风险。

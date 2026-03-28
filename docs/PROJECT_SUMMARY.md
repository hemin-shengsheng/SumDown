# SumDown 项目总结（沉淀文档）

> 文档目的：记录当前已交付的「视频链接解析与下载」能力、技术选型、关键设计与合规边界，便于后续维护、交接与扩展（如 AI 总结、付费等）。

---

## 1. 项目定位

- **名称**：SumDown  
- **形态**：轻量 Web 应用——落地页 + 工具台 + 免责与定价占位。  
- **核心价值**：用户粘贴视频页 URL → 服务端用 **yt-dlp** 拉取元数据 → 按需创建下载任务 → 浏览器拉取合并后的文件。  
- **原则**：不自行实现各站解析逻辑；**封装开源 yt-dlp**，降低维护与法律技术风险；强调**学习、有权内容、遵守平台条款**。

---

## 2. 技术架构（当前实现）

| 层级 | 技术 | 说明 |
|------|------|------|
| 前端 | Vite 5 + React 18 + TypeScript + Tailwind | 响应式、工具页三种下载模式、画质档位、封面/简介展示、ffmpeg 自检条 |
| 后端 | FastAPI + Uvicorn | REST API、CORS、内存任务表、后台线程池执行阻塞式下载 |
| 下载引擎 | yt-dlp（PyPI） | `extract_info` / `download`，格式选择器统一在 `ytdlp_service.py` |
| 合并 | ffmpeg | DASH 分轨合并为 MP4；探测顺序见下文 |
| 可选依赖 | imageio-ffmpeg | PATH 无 ffmpeg 时的兜底二进制 |
| 容器 | Docker Compose | 仅后端镜像（含系统 ffmpeg），卷挂载临时目录 |

**数据持久化**：MVP **无数据库**；下载任务与文件路径存内存，`job_ttl_seconds` 到期后清理临时文件。

---

## 3. 核心功能清单（已完成）

### 3.1 解析

- `POST /api/resolve`：单链接元数据（标题、简介、封面、时长、画质档位、简化格式列表等）。  
- `POST /api/resolve-batch`：最多 10 条 URL **串行**解析，降低风控压力。

### 3.2 下载

- `POST /api/download/start`：创建异步任务，请求体支持：  
  - `media_mode`：`merge`（音视频合并） / `video_only` / `audio_only`  
  - `quality`：`best` 或具体高度（与解析得到的 `quality_tiers` 对齐）  
  - `format_id`：保留字段，一般前端传 `null`  
- `GET /api/download/status/{job_id}`：轮询状态。  
- `GET /api/download/file/{job_id}`：完成后下载；**文件名**基于视频标题清理生成（`DownloadResult.display_filename`）。

### 3.3 健壮性与体验

- **重试**：`retries` / `fragment_retries` / `file_access_retries` + `continuedl`，弱网更稳。  
- **失败清理**：任务失败时清理 `job_id` 前缀临时文件；下载异常时清理 `.part` 等碎片。  
- **ffmpeg 探测**：`GET /api/system/capabilities` + 前端工具页展示是否通过 `ffmpeg -version`。  
- **Windows WinGet**：自动扫描 `%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg*\**\bin\ffmpeg.exe`（不硬编码版本路径）。  
- **限流**：解析与创建下载任务的滑动窗口限流（按 IP）。

### 3.4 其他路由

- `GET /health`  
- `POST /api/billing/checkout-placeholder`：Stripe 占位（环境变量控制返回 501/200）  
- 前端：首页、工具、免责、定价（Pro 占位）

---

## 4. 关键代码入口

| 模块 | 路径 | 职责 |
|------|------|------|
| API 与任务 | `backend/app/main.py` | 路由、限流、后台任务、错误文案 |
| yt-dlp 封装 | `backend/app/ytdlp_service.py` | 格式链、画质档位、下载结果、ffmpeg 解析、WinGet 扫描 |
| 配置 | `backend/app/config.py` | 环境变量与默认值 |
| 安全 | `backend/app/security.py` | URL 校验、防简单 SSRF |
| 前端 API | `frontend/src/api.ts` | 请求封装 |
| 工具页 | `frontend/src/pages/Tool.tsx` | 交互主流程 |

---

## 5. ffmpeg 与 B 站类站点说明

- 多数高清资源为 **视频轨 + 音频轨分离**，**合并下载必须 ffmpeg**（或等价合并工具）。  
- 解析顺序：**`FFMPEG_LOCATION` / `.env` → `PATH` → WinGet Gyan 包 → `imageio-ffmpeg`**。  
- 无可用 ffmpeg 时，合并模式会退化为「单文件含音画」选择器；对**纯 DASH** 站点可能仍不可用——此时应安装或配置 ffmpeg。

---

## 6. 合规与风险（摘要）

- 产品内提供**免责声明**页面；README 与文档强调仅供有权内容与学习用途。  
- 技术侧：可选域名白名单、限流、单文件大小上限；**无法消除**版权、ToS 与封号风险，由使用者与部署者自担。  
- 公开部署前建议评估日志、审计与滥用处置策略。

---

## 7. 后续可扩展方向（未在本 MVP 实现）

- **视频总结 / 字幕翻译**：先 yt-dlp 抽取字幕，再对接 LLM（需 API Key 与单独模块）。  
- **真实付费**：替换结账占位，接入 Stripe Webhook 与鉴权。  
- **持久化**：任务队列 Redis、对象存储、用户表等。  
- **前端一体化部署**：静态资源由 Nginx 或 FastAPI `StaticFiles` 同域托管。

---

## 8. 版本与验证

- 后端单测：`cd backend && pytest -q`（Mock yt-dlp，不依赖外网）。  
- 本地联调：后端 `8000` + 前端 `5173`，工具页 ffmpeg 自检为绿后再测合并下载。  
- 设计系统参考：`design-system/sumdown/MASTER.md`（ui-ux-pro-max 生成）。

---

## 9. 文档索引

- 使用与命令：`README.md`  
- 本沉淀总结：`docs/PROJECT_SUMMARY.md`  
- 推送到 GitHub：`docs/GITHUB_PUSH.md`  
- 后端环境示例：`backend/.env.example`  
- 前端环境示例：`frontend/.env.example`

---

*文档随仓库维护；重大架构变更时请同步更新本节。*

# SumDown 总结与更新（2026-03-30）

## 目标
解决长视频下载体验问题（404/进度卡顿），并增强对抖音（Douyin）的免 Cookie 解析下载能力。

## Douyin 免 Cookie 专用解析/下载模块
- 抖音短链/分享链接（如 `v.douyin.com`）不再走 `yt-dlp`。
- 新增 `backend/app/douyin_service.py`，对 `douyin.com` / `v.douyin.com` 做：
  - 302 跳转解析得到 `video_id`
  - 调用公开接口（`iesdouyin.com`）获取播放信息
  - 无水印：将播放地址中的 `playwm` 替换为 `play`
- 当音频直链不可用时，提供 `audio_only` 兜底：先下载无水印视频，再由后端 `ffmpeg` 抽取音频（m4a）。

## Phase 1：修复下载完成后偶发 404（文件提前清理）
- `backend/app/jobs.py`：
  - 为任务记录 `finished_at`
  - `done/error` 状态下按 `finished_at + done_file_retention_seconds` 保留文件，避免前端状态延迟导致 `GET /api/download/file/{task_id}` 找不到文件

## Phase 2：WebSocket 实时推送进度（轮询兜底）
- 后端新增 WebSocket：`/ws/download/{task_id}`
  - 连接后先发送 `snapshot`（当前 status/error/progress + done 时的下载路径）
  - 下载中通过 `yt-dlp progress_hooks` 推送 `progress`（percent/speed/eta）
  - 完成/失败时推送 `done/error`
- `POST /api/download/start` 现在返回 `ws_url`
- 前端优先使用 WebSocket 展示进度；当 WS 不可用时仍保留轮询接口兜底。

## 前端改进
- `frontend/src/pages/Tool.tsx`
  - 增加下载进度条（基于 WS 推送的 percent；无 percent 时使用指示态）
  - 解析成功后的元信息（输入链接、标题/封面等）写入 `localStorage`，刷新页面后可自动恢复展示

## 验证
- 后端：`pytest -q` 已通过（19 passed）
- 前端：`npm run build` 已通过


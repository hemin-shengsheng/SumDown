# AI 字幕获取与总结功能 — 状态沉淀（待续）

> **文档目的**：在上下文受限时，为下一窗口的继续开发提供**单一事实来源**：当前做到哪一步、为何尚不能视为「已完成」、建议从何处接着做。  
> **结论（请先读）**：**「获取字幕 + DeepSeek 总结」相关能力已有一部分代码与接口落地，但整体功能仍未达到可对外宣称完成的标准，需要进一步迭代。**

---

## 1. 为何视为「尚未完成」

| 维度 | 说明 |
|------|------|
| **产品完成度** | 核心下载链路成熟；AI 总结为**增量能力**，尚未与主流程做同等强度的联调、验收与边界测试。 |
| **字幕来源差异** | B 站无官方字幕时依赖**公开弹幕聚合**作为文本来源，与「真正字幕」在质量与语义上不等价；无弹幕/接口异常时仍可能失败。 |
| **全平台** | 非 B 站主要依赖 **yt-dlp** 列字幕；各站策略不一，未做系统性覆盖与失败分级。 |
| **大模型侧** | 依赖服务端 `DEEPSEEK_API_KEY` 与网络；长视频截断、流式 SSE、错误重试等未做完整压测与监控。 |
| **工程化** | 缺少与 `docs/PROJECT_SUMMARY.md` 的同步更新、发布说明与端到端自动化测试（含真实 API 的集成测试可缺失）。 |

因此：**在下一窗口应继续以实现「稳定可用的字幕获取 + 可验收的 AI 总结」为目标**，本文件仅作交接，不替代需求评审与测试清单。

---

## 2. 当前已实现（代码层面，便于续作）

### 2.1 后端

- **`SubtitleExtractor` 协议**与 **`BilibiliSubtitleExtractor`**（`backend/app/subtitle_extractor.py`）：B 站优先 `player/v2` 官方字幕；失败则 **`comment.bilibili.com/{cid}.xml` 弹幕**聚合为伪字幕（`source: bilibili_danmaku`）。
- **`transcript_service.get_transcript`**：BV 链接走 B 站提取器；其它 URL 走 **yt-dlp** 字幕/自动字幕（`backend/app/transcript_service.py`）。
- **总结 API**（`backend/app/summarize_routes.py`，经 `attach_summarize_routes` 挂载）：  
  `POST /api/summarize/subtitles`、`/generate`、`/generate/stream`（SSE）、`/chat`。  
- **DeepSeek**：`backend/app/deepseek_service.py`；配置见 **`backend/summarize_settings.py`** / **`backend/summarize.env.example`**（含可选 `YTDLP_COOKIEFILE`）。
- **弹幕场景 LLM 前缀**：`bilibili_danmaku` 时在 `summarize_routes._llm_prompt_text` 中增加说明，减轻模型误读口语弹幕。

### 2.2 前端

- 路由 **`/tool/summarize`**（`frontend/src/pages/ToolSummarize.tsx` + `summarizeApi.ts`）；导航「AI总结」；会话内 **`sessionStorage`** 暂存状态。

### 2.3 测试

- 后端单测含字幕解析、cookies 解析、弹幕解析等（`backend/tests/test_transcript_*.py`、`test_bilibili_danmaku.py` 等）；**不替代**真实链路与 DeepSeek 联调。

---

## 3. 已知局限与风险（续作时需直面）

- **「无登录字幕」**：B 站部分稿件仅登录态下发官方字幕；当前无 Cookie 时依赖弹幕，**不能承诺与站内「字幕」一致**。
- **弹幕质量**：噪声大、顺序跳跃、与画面不同步，总结仅供参考。
- **合规**：弹幕与字幕的使用范围仍须符合平台规则与免责声明；日志与内容外送（DeepSeek）需在部署层自行评估。

---

## 4. 建议在下一窗口优先完成的事项（可当作任务列表）

1. **定义「完成」标准**：例如哪些站点、哪些场景必须通过验收（含无 Cookie B 站、YouTube 有 CC 等）。  
2. **端到端验证**：配置生产级 `DEEPSEEK_API_KEY`，对典型 BV / YouTube 链接跑通：拉文本 → 同步生成 → 流式生成 → 多轮问答。  
3. **失败体验**：统一 422/503 文案、前端引导（换链、配置 Cookie、重试）。  
4. **与主文档对齐**：将定稿能力同步写入 `docs/PROJECT_SUMMARY.md` 与发布说明。  
5. **（按需）** 增强非 B 站字幕策略、弹幕 protobuf 全量、或 ASR（若产品允许）——需单独评审。

---

## 5. 相关路径速查

| 用途 | 路径 |
|------|------|
| B 站提取策略 | `backend/app/subtitle_extractor.py` |
| 弹幕 XML | `backend/app/bilibili_danmaku.py` |
| 转录与 yt-dlp | `backend/app/transcript_service.py` |
| 总结路由 | `backend/app/summarize_routes.py` |
| DeepSeek | `backend/app/deepseek_service.py` |
| 环境变量示例 | `backend/summarize.env.example` |
| 前端 AI 页 | `frontend/src/pages/ToolSummarize.tsx` |

---

## 6. 修订记录

| 日期 | 说明 |
|------|------|
| 2026-04-01 | 初稿：标明 AI 字幕与总结为**未完成、待续**，供下一窗口继续实现与验收。 |

---

*若本页与代码不一致，以仓库当前代码为准；定稿后请同步更新本节与 `PROJECT_SUMMARY.md`。*

# local-subtitle-asr

本地中文语音识别字幕服务：**一个音频进，一份 SRT 出**。不联网、不花钱，给 B 站无字幕视频做兜底。

## 1. 这个工具为什么存在

B 站视频有官方字幕就直接用；没有字幕的视频，管理台原来接火山引擎 ASR，额度在 2025 年 9~11 月前后过期，不再续费。

替代方案是把 GPT-SoVITS 里自带的达摩院 paraformer（中文 ASR）+ 标点模型独立出来，做成一个常驻服务。它不依赖任何云端账号，跑在本地显卡上。

## 2. 它解决什么、不解决什么

**解决**：中文口播、访谈、VLOG、游戏解说这类音频 → 可读的 SRT + 带统计的 JSON。

**不解决**：

| 不做 | 原因 |
|---|---|
| 人声分离（UVR5） | 文本相似度 0.9703，每小时多花 3.5 分钟，收益只在专名 |
| 字幕编辑 / 批量导入 | 第一期只要"音频进、字幕出" |
| 多语言（英/粤） | 本期只做中文 |
| 说话人分离 | 模型不支持；多人抢话会漏字，只做覆盖率告警 |
| 断点续跑 / 分窗解码 | 2 小时音频约 3~4 分钟，重跑更省事 |
| 空字幕行 | 规范与解析器都不支持，写了会被丢弃 |

已知边界（不修）：专名会漂（猫诺→毛诺）、标点偶尔断在语气词、多人重叠漏字、段内时间按字数分摊误差 1~2 秒。

## 3. 工作原理

```
上传/命令行 → ffmpeg 解码 16k 单声道
→ Slicer 切片（-28 dB / 最短 2000 ms / 间隔 300 ms / hop 10 ms / 保留静音 500 ms）
→ 15 秒限长（最低能量点切，切点落在静音才补 200 ms 重叠）
→ 按总秒数 ≤120 秒分批送 paraformer
→ 空段合并相邻段重试一次
→ 标点模型补标点
→ 断行（标点分句 + 贪心装行 ≤18 字）+ 守恒自检（失败只降级为整行）
→ 短空档 chaining（<0.5 秒）
→ SRT（只含语音文本）+ JSON（统计 / gaps / warnings）
```

## 4. 参数说明（为什么是这个默认值）

| 参数 | 默认 | 为什么 | 调大/调小 |
|---|---|---|---|
| `slice.threshold_db` | -28 | -34 在带轻 BGM 的音频上切出 171 秒长段；-28 切出 99 段、最长 13.1 秒 | 调高切碎易断词；调低切整、显存升 |
| `slice.min_length_ms` | 2000 | 一行字幕的合理下限 | 调大句更整；调小更碎 |
| `slice.min_interval_ms` | 300 | 换气停顿阈值 | 调大不易切 |
| `slice.hop_size_ms` | 10 | 音量曲线粒度 | 调小更细更慢 |
| `slice.max_sil_kept_ms` | 500 | 每段尾部保留的静音 | 影响出字时机 |
| `segment.max_seconds` | 15 | 显存峰值由最长单段决定：13 秒 0.88 GB，171 秒 7.46 GB | 调大显存飙升 |
| `asr.batch_seconds` | 120 | 控制批内 padding | 调大更快但显存高 |
| `line.max_chars` | 18 | 实测平均 12.8 字 | 调小更碎；调大行更长 |
| `gap.min_record_seconds` | 1.5 | 低于此不记，避免上千条噪声 | 调小噪声多 |
| `gap.close_below_seconds` | 0.5 | Netflix chaining 做法，避免字幕闪 | — |
| `upload.max_mb` | 500 | 2 小时 16k 单声道约 60 MB | — |

## 5. 使用方法

```powershell
# 1) 装运行时与模型（只做一次，约 6.5 GB）
.\scripts\install_runtime.ps1

# 2) 命令行：音频进，SRT 出
.\runtime\python.exe -m app.cli "D:\audio\xxx.mp3" -o data\output

# 3) 起服务（单实例，端口 18765）
.\scripts\start.ps1
# 浏览器打开 http://127.0.0.1:18765
```

接口（`http://127.0.0.1:18765`）：

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/health` | status（loading/ready/busy/error）、pid、模型、队列、显存 |
| POST | `/v1/jobs` | multipart：`file`、`language`；返回 `job_id` |
| GET | `/v1/jobs?limit=` | 最近任务 |
| GET | `/v1/jobs/{id}` | 状态、阶段、已处理段/总段、耗时 |
| GET | `/v1/jobs/{id}/result?format=json\|srt` | 下载结果 |
| DELETE | `/v1/jobs/{id}` | 取消排队中的任务 |
| GET | `/openapi.json` | 机器可读契约 |

## 6. 常见问题

| 现象 | 原因 | 怎么办 |
|---|---|---|
| 字幕太长/太碎 | 行宽或切片参数不合口味 | 改 `line.max_chars`、`slice.threshold_db` |
| 专名认错 | 模型能力边界 | 无解；只能人工核对 |
| 大量空档 | BGM 重、多人抢话 | 看 JSON `warnings` 的 `low_coverage` |
| 服务起不来 | 端口被占 / 模型缺失 | 先跑 `install_runtime.ps1`；`/health` 看 `last_error` |
| 显存不足 | 单段超长 | 确认 `segment.max_seconds` 没被调大 |
| 任务中断 | 服务被杀/断电 | 重启后状态变 `interrupted`，重新上传即可 |

## 7. 环境与模型清单

| 项 | 版本 / 来源 |
|---|---|
| Python | 3.9.13（来自 GPT-SoVITS `runtime/`） |
| torch | 2.0.0+cu118 |
| funasr | 1.0.27 |
| modelscope | 1.10.0 |
| fastapi / uvicorn | 0.112.1 / 0.20.0 |
| paraformer-large | 848 MB，iic 中文通用模型 |
| ct-punc | 283 MB |
| fsmn-vad | 4 MB（备用，本期未启用） |
| 显卡 | RTX 4070 Ti SUPER 16 GB |

运行时与模型都**不进 Git**（`.gitignore` 已排除），换机器按第 5 节装一次。

自检命令：

```powershell
.\runtime\python.exe -c "from funasr import AutoModel; print('ok')"
```

## 8. 实测数据（2026-12-06）

| 样本 | 时长 | 段/行 | 耗时 | RTF |
|---|---|---|---|---|
| 猫诺·十一月 | 426.7 s | 131 / 150 | 10.9 s | 0.023（首跑含预热） |
| 猫诺·年度总结 | 859.5 s | 248 / 296 | 10.2 s | 0.009 |
| 小林·窗外录音 | 802.5 s | 208 / 277 | 9.6 s | 0.010 |
| 九段拼接（1 小时档） | 3840 s | 985 / 1271 | 31.8 s | 0.006 |

1 小时音频 31.8 秒完成，显存增量约 150 MB（模型常驻约 1.1 GB）。

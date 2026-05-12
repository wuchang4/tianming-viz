# 🔱 天命AI · 可视化控制台 v2

> 天命·生息架构 (Destiny-Breath Architecture) 的可视化交互控制台。不是看板，是能真正操作AI Agent的Web控制台。

## 功能

| 模块 | 能力 |
|------|------|
| **三省图执行引擎** | 输入任务 → 实时执行 → 每步状态可视化（中书省→门下省‖尚书省并行→执行→AAR） |
| **天行军Agent舰队** | 一键spawn斥候/谋士/文官/动态Agent，实时看执行结果 |
| **五层记忆系统** | 浏览器直接写入记忆 + 语义搜索（nomic-embed-text 768维） |
| **语义技能索引** | 165个技能向量索引，输入任务描述自动匹配最相关技能 |
| **OTEL心跳监控** | 手动触发架构健康检查，Span追踪树 + 指标图表 |
| **任务执行追踪** | 检查点时间线，中断恢复可视化 |

## 技术栈

- **后端**: FastAPI + Python 3.13
- **前端**: 原生 HTML/CSS/JS + ECharts
- **数据源**: 读取 `~/.clawdbot/` 下的天命架构真实数据
- **向量检索**: Ollama + nomic-embed-text (768d)

## 快速启动

```bash
pip install fastapi uvicorn
python -m uvicorn server:app --host 0.0.0.0 --port 8081
# 浏览器打开 http://localhost:8081
```

## API 端点

### 只读
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/overview` | 系统总览 |
| GET | `/api/graph/topology` | 三省图拓扑结构 |
| GET | `/api/graph/status` | 三省图当前状态 |
| GET | `/api/military/agents` | 天行军Agent列表 |
| GET | `/api/memory/layers` | 五层记忆系统状态 |
| GET | `/api/skills/count` | 技能统计 |
| GET | `/api/heartbeat/status` | 心跳诊断数据 |
| GET | `/api/heartbeat/traces` | OTEL追踪数据 |
| GET | `/api/tracker/tasks` | 任务检查点 |

### 可操作
| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/graph/execute` | 通过三省图执行任务 |
| POST | `/api/memory/write` | 写入记忆 |
| POST | `/api/memory/search` | 语义搜索记忆 |
| POST | `/api/skills/search` | 语义搜索技能 |
| POST | `/api/military/spawn` | spawn Agent |
| POST | `/api/heartbeat/trigger` | 手动触发心跳 |
| GET  | `/api/skills/detail/{name}` | 查看技能详情 |
| GET  | `/api/memory/read/{layer}` | 读取记忆层级 |

## 架构依赖

本项目是天命架构的可视化前端，底层依赖以下脚本（位于 `~/.workbuddy/skills/destiny-engine/scripts/`）：

- `province_graph.py` v3 — 三省图状态机（并行+Reducer+子图）
- `meta_agent.py` — Meta-Agent动态调度
- `execution_tracer.py` v2 — OTEL兼容执行追踪
- `skill_index.py` — 语义技能索引
- `vector_memory.py` — 向量记忆检索

## 许可

MIT

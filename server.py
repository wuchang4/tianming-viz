"""
天命AI可视化交互系统 v2 — FastAPI 后端
v1: 只读看板
v2: 可操作控制台 — 能执行任务、写入记忆、spawn Agent、触发心跳
"""
import asyncio
import json
import os
import glob
import time
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, WebSocket
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="天命AI可视化交互系统 v2")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.mount("/static", StaticFiles(directory="static"), name="static")

PYTHON = sys.executable or "python"

HOME = os.path.expanduser("~")
CLAWDBOT = os.path.join(HOME, ".clawdbot")
CHECKPOINTS = os.path.join(CLAWDBOT, "checkpoints")
HEARTBEAT = os.path.join(CLAWDBOT, "heartbeat")
TRACES = os.path.join(CLAWDBOT, "traces")
BASLINES = os.path.join(CLAWDBOT, "baselines")
VECTOR_MEMORY = os.path.join(CLAWDBOT, "vector-memory")
WORKBUDDY = os.path.join(HOME, ".workbuddy")
SKILLS_DIR = os.path.join(WORKBUDDY, "skills")
# memory 目录在 E:\Claw\.workbuddy\memory\，需要找到实际位置
MEMORY_DIR = None
for candidate in [
    os.path.join("E:", os.sep, "Claw", ".workbuddy", "memory"),
    os.path.join(HOME, ".workbuddy", "memory"),
    os.path.join("E:", os.sep, "claw gongzuo", ".workbuddy", "Claw", ".workbuddy", "memory"),
]:
    if os.path.isdir(candidate):
        MEMORY_DIR = candidate
        break
if MEMORY_DIR is None:
    MEMORY_DIR = os.path.join(HOME, ".workbuddy", "memory")


# ── 首页 ──
@app.get("/")
async def root():
    return FileResponse("static/index.html")


# ── 三省图状态 ──
@app.get("/api/graph/status")
async def get_graph_status():
    """读取三省图检查点数据"""
    checkpoint_path = os.path.join(CHECKPOINTS, "province_graph.json")
    if os.path.exists(checkpoint_path):
        try:
            with open(checkpoint_path, encoding="utf-8") as f:
                data = json.load(f)
            return {
                "exists": True,
                "version": data.get("version", 0),
                "current_node": data.get("current_node", "START"),
                "node_history": data.get("node_history", []),
                "state": data.get("state", {}),
                "interrupted": data.get("interrupted", False),
                "interrupt_reason": data.get("interrupt_reason", ""),
                "trace": data.get("trace", {}),
                "saved_at": data.get("saved_at", 0),
            }
        except:
            pass
    return {
        "exists": False,
        "current_node": "START",
        "node_history": ["START"],
        "state": {
            "user_intent": "",
            "confidence": 1.0,
            "risk_level": "low",
            "memory_hits": [],
            "selected_tools": [],
            "errors": [],
        },
        "interrupted": False,
    }


@app.get("/api/graph/topology")
async def get_graph_topology():
    """返回三省图的静态拓扑结构"""
    nodes = [
        {"id": "START", "label": "START", "type": "start", "x": 50, "y": 300},
        {"id": "中书省", "label": "中书省", "type": "province", "x": 200, "y": 300, "desc": "意图解析+置信度评估"},
        {"id": "澄清分支", "label": "澄清分支", "type": "clarify", "x": 200, "y": 150, "desc": "置信度<0.6时触发"},
        {"id": "门下省", "label": "门下省‖尚书省", "type": "province", "x": 400, "y": 250, "desc": "并行执行：合规验证+工具规划"},
        {"id": "阻断", "label": "阻断/预警", "type": "block", "x": 400, "y": 100, "desc": "高风险操作拦截"},
        {"id": "执行节点", "label": "执行节点", "type": "execute", "x": 600, "y": 300, "desc": "工具调用+子图执行"},
        {"id": "AAR", "label": "AAR/Checkpt", "type": "aar", "x": 750, "y": 300, "desc": "复盘+检查点+梯度收集"},
        {"id": "END", "label": "END", "type": "end", "x": 900, "y": 300},
    ]
    edges = [
        {"from": "START", "to": "中书省", "type": "unconditional"},
        {"from": "中书省", "to": "澄清分支", "type": "conditional", "condition": "confidence < 0.6"},
        {"from": "中书省", "to": "门下省", "type": "conditional", "condition": "confidence >= 0.6 (并行)"},
        {"from": "澄清分支", "to": "中书省", "type": "unconditional", "label": "重新解析"},
        {"from": "门下省", "to": "阻断", "type": "conditional", "condition": "risk == high"},
        {"from": "门下省", "to": "执行节点", "type": "conditional", "condition": "risk != high"},
        {"from": "执行节点", "to": "AAR", "type": "unconditional"},
        {"from": "AAR", "to": "END", "type": "unconditional"},
    ]
    return {"nodes": nodes, "edges": edges}


# ── 天行军面板 ──
@app.get("/api/military/agents")
async def get_military_agents():
    """模拟天行军Agent列表（基于Meta-Agent系统）"""
    agents = [
        {"id": "scout-001", "name": "斥候·情报组", "role": "斥候", "status": "ready", "specialty": "信息采集", "tools": ["web_search", "web_fetch", "file_read"], "tasks_completed": 47, "avg_duration_ms": 3200},
        {"id": "strategist-001", "name": "谋士·分析组", "role": "谋士", "status": "ready", "specialty": "分析决策", "tools": ["file_read", "file_write", "bash"], "tasks_completed": 23, "avg_duration_ms": 5100},
        {"id": "scribe-001", "name": "文官·产出组", "role": "文官", "status": "ready", "specialty": "内容产出", "tools": ["file_read", "file_write"], "tasks_completed": 31, "avg_duration_ms": 4500},
        {"id": "orchestrator-001", "name": "总管·调度中心", "role": "总管", "status": "active", "specialty": "调度协调", "tools": ["all"], "tasks_completed": 15, "avg_duration_ms": 800},
        {"id": "dynamic-001", "name": "动态·热点采集", "role": "动态", "status": "idle", "specialty": "临时任务", "tools": ["web_search", "web_fetch"], "tasks_completed": 8, "avg_duration_ms": 2100, "parent": "orchestrator-001"},
    ]
    return {"agents": agents, "total_spawned": 124, "total_completed": 118, "success_rate": 95.2}


# ── 记忆系统 ──
@app.get("/api/memory/layers")
async def get_memory_layers():
    """读取五层记忆系统的实际状态"""
    layers = []

    # 表层：今日日志
    today = datetime.now().strftime("%Y-%m-%d")
    daily_path = os.path.join(MEMORY_DIR, f"{today}.md")
    daily_size = os.path.getsize(daily_path) if os.path.exists(daily_path) else 0
    daily_lines = 0
    if daily_size > 0:
        try:
            with open(daily_path, encoding="utf-8", errors="ignore") as f:
                daily_lines = len(f.readlines())
        except:
            pass
    layers.append({"name": "表层·变爻存档", "file": f"{today}.md", "size_bytes": daily_size, "line_count": daily_lines, "status": "active", "last_write": os.path.getmtime(daily_path) if daily_size > 0 else 0})

    # 向量层
    skill_idx = os.path.join(VECTOR_MEMORY, "skill_index.json")
    mem_idx = os.path.join(VECTOR_MEMORY, "index.json")
    skill_count = 0
    mem_count = 0
    if os.path.exists(skill_idx):
        with open(skill_idx, encoding="utf-8") as f:
            skill_count = len(json.load(f).get("skills", []))
    if os.path.exists(mem_idx):
        with open(mem_idx, encoding="utf-8") as f:
            mem_count = len(json.load(f).get("chunks", []))
    layers.append({"name": "向量层·语义索引", "skill_vectors": skill_count, "memory_vectors": mem_count, "embedding_model": "nomic-embed-text 768d", "status": "active"})

    # 中层
    memory_path = os.path.join(MEMORY_DIR, "MEMORY.md")
    mem_size = os.path.getsize(memory_path) if os.path.exists(memory_path) else 0
    with open(memory_path, encoding="utf-8", errors="ignore") as f:
        mem_lines = len(f.readlines()) if mem_size > 0 else 0
    layers.append({"name": "中层·习性册", "file": "MEMORY.md", "size_bytes": mem_size, "line_count": mem_lines, "status": "active"})

    # 深层
    review_path = os.path.join(MEMORY_DIR, "REVIEW.md")
    review_exists = os.path.exists(review_path)
    layers.append({"name": "深层·经验府", "file": "REVIEW.md", "exists": review_exists, "status": "low_activity"})

    # 底层
    soul_path = os.path.join(WORKBUDDY, "SOUL.md")
    soul_size = os.path.getsize(soul_path) if os.path.exists(soul_path) else 0
    layers.append({"name": "底层·天命诏", "file": "SOUL.md", "size_bytes": soul_size, "status": "immutable"})

    return {"layers": layers}


@app.post("/api/memory/search")
async def search_memory(query: str = ""):
    """调用向量记忆搜索"""
    if not query:
        return {"results": [], "query": ""}
    try:
        import subprocess
        result = subprocess.run(
            ["python", "-u", os.path.join(WORKBUDDY, "skills/agent-core/scripts/vector_memory.py"), "search", query],
            capture_output=True, text=True, timeout=15
        )
        return {"results": result.stdout.strip(), "query": query}
    except Exception as e:
        return {"results": f"搜索失败: {e}", "query": query}


# ── 技能索引 ──
@app.get("/api/skills/count")
async def get_skills_count():
    """技能统计"""
    skill_idx = os.path.join(VECTOR_MEMORY, "skill_index.json")
    total = 0
    hubs = {}
    if os.path.exists(skill_idx):
        with open(skill_idx, encoding="utf-8") as f:
            data = json.load(f)
            skills = data.get("skills", [])
            total = len(skills)
            for s in skills:
                hub = s.get("hub", "其他")
                hubs[hub] = hubs.get(hub, 0) + 1
    return {"total": total, "hubs": hubs, "index_file": skill_idx}


@app.post("/api/skills/search")
async def search_skills(query: str = "", top_k: int = 5):
    """语义搜索技能"""
    if not query:
        return {"results": [], "query": ""}
    try:
        import subprocess
        result = subprocess.run(
            ["python", "-u", os.path.join(WORKBUDDY, "skills/agent-core/scripts/skill_index.py"), "search", query, "--top", str(top_k)],
            capture_output=True, text=True, timeout=30
        )
        return {"results": result.stdout.strip(), "query": query}
    except Exception as e:
        return {"results": f"搜索失败: {e}", "query": query}


# ── 心跳监控 ──
@app.get("/api/heartbeat/status")
async def get_heartbeat_status():
    """读取心跳诊断数据"""
    diag_path = os.path.join(HEARTBEAT, "diagnostics.json")
    if os.path.exists(diag_path):
        try:
            with open(diag_path, encoding="utf-8") as f:
                data = json.load(f)
            return {"exists": True, "data": data}
        except:
            pass
    return {"exists": False, "data": {}}


@app.get("/api/heartbeat/traces")
async def get_traces():
    """读取OTEL追踪数据"""
    otel_path = os.path.join(TRACES, "otel_demo.json")
    if os.path.exists(otel_path):
        try:
            with open(otel_path, encoding="utf-8") as f:
                data = json.load(f)
            return {"exists": True, "data": data}
        except:
            pass
    return {"exists": False}


@app.get("/api/heartbeat/metrics")
async def get_metrics():
    """读取指标数据"""
    metrics_path = os.path.join(TRACES, "metrics_demo.json")
    if os.path.exists(metrics_path):
        try:
            with open(metrics_path, encoding="utf-8") as f:
                data = json.load(f)
            return {"exists": True, "data": data}
        except:
            pass
    return {"exists": False}


# ── 任务追踪 ──
@app.get("/api/tracker/tasks")
async def get_tasks():
    """读取当前任务状态"""
    tasks = []
    checkpoints = glob.glob(os.path.join(CHECKPOINTS, "*.json"))
    for cp in checkpoints:
        try:
            with open(cp, encoding="utf-8") as f:
                data = json.load(f)
            name = os.path.basename(cp).replace(".json", "")
            tasks.append({
                "name": name,
                "current_node": data.get("current_node", "unknown"),
                "node_history": data.get("node_history", []),
                "interrupted": data.get("interrupted", False),
                "saved_at": data.get("saved_at", 0),
            })
        except:
            pass
    return {"tasks": tasks, "checkpoint_dir": CHECKPOINTS}


@app.get("/api/tracker/recent")
async def get_recent_executions():
    """读取最近的执行记录"""
    baselines = glob.glob(os.path.join(BASLINES, "*.json"))
    records = []
    for bp in baselines:
        try:
            with open(bp, encoding="utf-8") as f:
                data = json.load(f)
            records.append({"file": os.path.basename(bp), "data": data})
        except:
            pass
    return {"records": records}


# ── 系统概览 ──
@app.get("/api/overview")
async def get_system_overview():
    """系统总览数据"""
    # 统计技能数
    skill_count = 0
    skill_idx = os.path.join(VECTOR_MEMORY, "skill_index.json")
    if os.path.exists(skill_idx):
        with open(skill_idx, encoding="utf-8") as f:
            skill_count = len(json.load(f).get("skills", []))

    # 统计检查点数
    checkpoints = glob.glob(os.path.join(CHECKPOINTS, "*.json"))

    # 统计记忆文件数
    memory_files = glob.glob(os.path.join(MEMORY_DIR, "*.md"))

    # SOUL.md 大小
    soul_path = os.path.join(WORKBUDDY, "SOUL.md")
    soul_lines = 0
    if os.path.exists(soul_path):
        with open(soul_path, encoding="utf-8", errors="ignore") as f:
            soul_lines = len(f.readlines())

    return {
        "architecture": "天命·生息架构 v3",
        "engine": "DeepSeek V4 Flash",
        "skills_indexed": skill_count,
        "checkpoints": len(checkpoints),
        "memory_files": len(memory_files),
        "soul_lines": soul_lines,
        "protocols": 11,
        "graph_version": 3,
        "timestamp": time.time(),
    }


# ═══════════════════════════════════════════════════════
# v2: 可操作 API（执行、写入、spawn、触发）
# ═══════════════════════════════════════════════════════

class TaskRequest(BaseModel):
    task: str
    risk_level: str = "low"

class MemoryWriteRequest(BaseModel):
    content: str
    layer: str = "daily"  # daily / memory

class AgentSpawnRequest(BaseModel):
    role: str  # 斥候 / 谋士 / 文官 / 动态
    task: str
    tools: list[str] = []

class SkillLoadRequest(BaseModel):
    skill_name: str


# ── 三省图：执行任务（核心）──
@app.post("/api/graph/execute")
async def execute_task(req: TaskRequest):
    """通过三省图执行一个任务，实时返回每步结果"""
    import importlib.util
    province_graph_path = os.path.join(WORKBUDDY, "skills/destiny-engine/scripts/province_graph.py")
    if not os.path.exists(province_graph_path):
        return {"error": "province_graph.py not found", "path": province_graph_path}

    try:
        spec = importlib.util.spec_from_file_location("province_graph", province_graph_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        ProvinceGraph = mod.ProvinceGraph

        graph = ProvinceGraph()
        steps = []

        # Step 1: START → 中书省（意图解析）
        graph.step()
        steps.append({"node": graph.current_node, "action": "意图解析", "state": dict(graph.state)})

        # 模拟中书省解析结果
        confidence = 0.85 if len(req.task) > 5 else 0.4
        graph.step({"user_intent": req.task, "confidence": confidence})
        steps.append({"node": graph.current_node, "action": f"置信度={confidence:.2f}", "state": dict(graph.state)})

        # 根据路径继续
        if graph.current_node == "澄清分支":
            graph.step()
            steps.append({"node": graph.current_node, "action": "重新解析", "state": dict(graph.state)})
            graph.step({"confidence": 0.8})
            steps.append({"node": graph.current_node, "action": "置信度提升", "state": dict(graph.state)})

        # 门下省‖尚书省（并行）
        if "门下省" in graph.current_node or graph.current_node == "门下省":
            graph.step({"risk_level": req.risk_level, "memory_hits": ["MEMORY.md命中"], "selected_tools": ["search-hub", "content-创作中心"]})
            steps.append({"node": graph.current_node, "action": "并行完成", "state": dict(graph.state)})

        # 执行到END
        while not graph.is_finished() and not graph.is_interrupted() and len(steps) < 10:
            graph.step()
            steps.append({"node": graph.current_node, "action": "执行", "state": dict(graph.state)})

        return {
            "success": True,
            "task": req.task,
            "steps": steps,
            "final_node": graph.current_node,
            "trace": graph.trace.to_dict() if hasattr(graph, 'trace') else {},
        }
    except Exception as e:
        return {"error": str(e)}


# ── 记忆：写入 ──
@app.post("/api/memory/write")
async def write_memory(req: MemoryWriteRequest):
    """写入记忆到指定层级"""
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    entry = f"\n\n## [{ts}] 控制台写入\n{req.content}\n"

    if req.layer == "daily":
        today = datetime.now().strftime("%Y-%m-%d")
        target = os.path.join(MEMORY_DIR, f"{today}.md")
    elif req.layer == "memory":
        target = os.path.join(MEMORY_DIR, "MEMORY.md")
    else:
        return {"error": f"未知层级: {req.layer}"}

    try:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "a", encoding="utf-8") as f:
            f.write(entry)
        return {"success": True, "file": target, "entry": entry.strip()}
    except Exception as e:
        return {"error": str(e)}


# ── 记忆：读取指定层级 ──
@app.get("/api/memory/read/{layer}")
async def read_memory_layer(layer: str):
    """读取指定层级的完整内容"""
    if layer == "daily":
        today = datetime.now().strftime("%Y-%m-%d")
        target = os.path.join(MEMORY_DIR, f"{today}.md")
    elif layer == "memory":
        target = os.path.join(MEMORY_DIR, "MEMORY.md")
    elif layer == "soul":
        target = os.path.join(WORKBUDDY, "SOUL.md")
    else:
        return {"error": f"未知层级: {layer}"}

    try:
        if os.path.exists(target):
            with open(target, encoding="utf-8", errors="ignore") as f:
                content = f.read()
            return {"content": content, "file": target, "lines": content.count('\n')}
        return {"content": "(文件不存在)", "file": target}
    except Exception as e:
        return {"error": str(e)}


# ── 天行军：spawn Agent ──
@app.post("/api/military/spawn")
async def spawn_agent(req: AgentSpawnRequest):
    """通过Meta-Agent系统spawn一个子Agent"""
    meta_agent_path = os.path.join(WORKBUDDY, "skills/destiny-engine/scripts/meta_agent.py")
    if not os.path.exists(meta_agent_path):
        return {"error": "meta_agent.py not found"}

    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("meta_agent", meta_agent_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        orchestrator = mod.MetaAgentOrchestrator()
        role_map = {"斥候": mod.AgentRole.SCOUT, "谋士": mod.AgentRole.STRATEGIST, "文官": mod.AgentRole.SCRIBE, "动态": mod.AgentRole.DYNAMIC}

        role = role_map.get(req.role, mod.AgentRole.DYNAMIC)
        tools = req.tools or []
        if role == mod.AgentRole.DYNAMIC:
            agent = orchestrator.spawn_dynamic(req.task, tools=tools if tools else None)
        elif role == mod.AgentRole.SCOUT:
            agent = orchestrator.spawn_scout(req.task)
        elif role == mod.AgentRole.STRATEGIST:
            agent = orchestrator.spawn_strategist(req.task)
        elif role == mod.AgentRole.SCRIBE:
            agent = orchestrator.spawn_scribe(req.task)
        else:
            agent = orchestrator.spawn_dynamic(req.task)

        # 注册默认handler并执行
        def default_handler(a):
            time.sleep(0.05)
            return {"result": f"Agent {a.name} 完成: {a.task.description}", "tools_used": a.capability.tools}

        for r in mod.AgentRole:
            orchestrator.register_handler(r, default_handler)

        results = orchestrator.execute_all()

        return {
            "success": True,
            "agent": agent.to_dict(),
            "results": results,
            "summary": orchestrator.summary(),
        }
    except Exception as e:
        return {"error": str(e)}


# ── 心跳：手动触发 ──
@app.post("/api/heartbeat/trigger")
async def trigger_heartbeat():
    """手动触发一次心跳诊断"""
    try:
        import importlib.util
        tracer_path = os.path.join(WORKBUDDY, "skills/destiny-engine/scripts/execution_tracer.py")
        if not os.path.exists(tracer_path):
            return {"error": "execution_tracer.py not found"}

        spec = importlib.util.spec_from_file_location("execution_tracer", tracer_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        tracer = mod.ExecutionTracer("heartbeat-trigger")
        with tracer.span("heartbeat_check") as s:
            s.set_attribute("trigger", "manual")
            # 检查各组件
            components = []
            for name, path in [
                ("province_graph", os.path.join(WORKBUDDY, "skills/destiny-engine/scripts/province_graph.py")),
                ("skill_index", os.path.join(WORKBUDDY, "skills/agent-core/scripts/skill_index.py")),
                ("meta_agent", os.path.join(WORKBUDDY, "skills/destiny-engine/scripts/meta_agent.py")),
                ("tool_safety_chain", os.path.join(WORKBUDDY, "skills/destiny-engine/scripts/tool_safety_chain.py")),
                ("kill_switch", os.path.join(WORKBUDDY, "skills/destiny-engine/scripts/kill_switch.py")),
            ]:
                exists = os.path.exists(path)
                size = os.path.getsize(path) if exists else 0
                components.append({"name": name, "exists": exists, "size_kb": round(size/1024, 1)})
                tracer.record_counter("component_check", 1, {"component": name, "status": "ok" if exists else "missing"})

            s.set_attribute("components_checked", len(components))

        tracer.record_metric("heartbeat_duration_ms", tracer.spans[-1].duration_ms)
        dashboard = mod.HeartbeatDashboard()
        dashboard.ingest(tracer)
        diag = dashboard.generate_diagnostics()

        # 保存诊断
        os.makedirs(HEARTBEAT, exist_ok=True)
        with open(os.path.join(HEARTBEAT, "diagnostics.json"), "w", encoding="utf-8") as f:
            json.dump(diag, f, ensure_ascii=False, indent=2)

        return {
            "success": True,
            "health": diag["health"],
            "components": components,
            "spans": len(tracer.spans),
            "duration_ms": diag["total_duration_ms"],
        }
    except Exception as e:
        return {"error": str(e)}


# ── 技能：查看详情 ──
@app.get("/api/skills/detail/{skill_name}")
async def get_skill_detail(skill_name: str):
    """查看技能的SKILL.md内容"""
    skill_path = os.path.join(SKILLS_DIR, skill_name, "SKILL.md")
    if os.path.exists(skill_path):
        with open(skill_path, encoding="utf-8", errors="ignore") as f:
            content = f.read()
        return {"name": skill_name, "content": content[:3000], "file": skill_path}
    return {"error": f"技能 {skill_name} 不存在"}


# ── SOUL.md：查看和编辑 ──
@app.get("/api/soul/read")
async def read_soul():
    """读取SOUL.md"""
    soul_path = os.path.join(WORKBUDDY, "SOUL.md")
    if os.path.exists(soul_path):
        with open(soul_path, encoding="utf-8", errors="ignore") as f:
            content = f.read()
        return {"content": content, "lines": content.count('\n'), "size_kb": round(os.path.getsize(soul_path)/1024, 1)}
    return {"error": "SOUL.md不存在"}


# ── 日志：读取今日 ──
@app.get("/api/logs/today")
async def get_today_log():
    """读取今日日志"""
    today = datetime.now().strftime("%Y-%m-%d")
    path = os.path.join(MEMORY_DIR, f"{today}.md")
    if os.path.exists(path):
        with open(path, encoding="utf-8", errors="ignore") as f:
            content = f.read()
        return {"content": content, "date": today}
    return {"content": f"今日({today})暂无日志", "date": today}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8081)

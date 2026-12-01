import json
import math
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from rollout_io import message_text, open_rollout, resolve_rollout


@lru_cache(maxsize=16)
def read_segment(path, signature):
    messages = []
    turn = {}
    seen = set()
    with open_rollout(path) as stream:
        for line in stream:
            if not line.endswith(b"\n"):
                break
            record = json.loads(line)
            if not isinstance(record, dict) or record.get("type") != "event_msg":
                continue
            payload = record.get("payload", {})
            if not isinstance(payload, dict):
                raise ValueError("聊天事件内容格式不合法")
            if payload.get("type") == "task_started":
                turn = {"turn_id": payload.get("turn_id"), "status": "inProgress", "started_at": payload.get("started_at"), "completed_at": None}
            elif payload.get("type") == "task_complete" and turn.get("turn_id") and payload.get("turn_id") == turn["turn_id"]:
                turn = {**turn, "status": "completed", "completed_at": payload.get("completed_at")}
            elif payload.get("type") == "turn_aborted" and turn.get("turn_id") and payload.get("turn_id") == turn["turn_id"]:
                turn = {**turn, "status": "interrupted"}
            if payload.get("type") != "item_completed":
                continue
            item = payload.get("item", {})
            if not isinstance(item, dict):
                raise ValueError("聊天消息事件格式不合法")
            if item.get("type") not in ("UserMessage", "AgentMessage", "userMessage", "agentMessage"):
                continue
            if item.get("id") in seen:
                continue
            if item.get("id"):
                seen.add(item["id"])
            text = message_text(item)
            if not isinstance(text, str) or not text.strip() or text.startswith("[external_agent_tool_") or text == "<EXTERNAL SESSION IMPORTED>":
                continue
            messages.append({"role": "user" if item["type"].lower() == "usermessage" else "assistant", "text": text})
    stat = path.stat()
    if (stat.st_ino, stat.st_mtime_ns, stat.st_size) != signature:
        raise ValueError("当前聊天记录正在变化，稍后重试")
    return messages, {key: value for key, value in turn.items() if key != "turn_id"}


def _seconds(value):
    if isinstance(value, bool) or value is None:
        return 0
    if isinstance(value, (int, float)):
        if not math.isfinite(value):
            return 0
        return value / 1000 if value > 100000000000 else value
    if isinstance(value, str) and value.strip():
        try:
            return datetime.fromisoformat(value.strip().replace("Z", "+00:00")).timestamp()
        except (ValueError, OverflowError, OSError):
            return 0
    return 0


def replacement_segment(path, identity, indexed_turn):
    if not path:
        return None
    path = resolve_rollout(path)
    stat = path.stat()
    with open_rollout(path) as stream:
        header = json.loads(stream.readline())
    metadata = header.get("payload", {}) if isinstance(header, dict) else {}
    if not isinstance(metadata, dict) or header.get("type") != "session_meta" or metadata.get("id", metadata.get("session_id")) != identity:
        raise ValueError("当前聊天记录身份不匹配")
    raw_created = metadata.get("timestamp") or header.get("timestamp")
    created = datetime.fromisoformat(str(raw_created).replace("Z", "+00:00")).timestamp()
    boundary = header.get("ordinal")
    if type(boundary) is not int or boundary < 0:
        raise ValueError("当前聊天记录缺少有效序号")
    messages, turn = read_segment(path, (stat.st_ino, stat.st_mtime_ns, stat.st_size))
    indexed_start = _seconds(indexed_turn["started_at"]) if indexed_turn else 0
    if indexed_turn and created <= indexed_start:
        tail_start = _seconds(turn.get("started_at"))
        later_turn = tail_start > indexed_start
        finished_turn = tail_start == indexed_start and dict(indexed_turn).get("status") in ("inProgress", "working") and turn.get("status") in ("completed", "interrupted")
        if not later_turn and not finished_turn:
            return None
    return {"boundary": boundary, "messages": messages, "turn": turn}

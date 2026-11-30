import io
import shutil
import subprocess
import threading
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

MAX_ARCHIVE_BYTES = 64 * 1024 * 1024
MAX_DECODED_BYTES = 128 * 1024 * 1024
DECODE_TIMEOUT = 15


def message_text(item):
    text = item.get("text")
    if text is not None and not isinstance(text, str):
        raise ValueError("聊天文字字段格式不合法")
    if text:
        return text
    content = item.get("content")
    if isinstance(content, str):
        return content
    if content is None:
        return ""
    if not isinstance(content, list):
        raise ValueError("聊天正文必须是文字或内容列表")
    texts = []
    for part in content:
        if isinstance(part, dict) and str(part.get("type", "text")).lower() in ("text", "input_text", "output_text"):
            if not isinstance(part.get("text", ""), str):
                raise ValueError("聊天内容的文字字段格式不合法")
            texts.append(part.get("text", ""))
    return "\n".join(texts)


def signature(path):
    stat = path.stat()
    return stat.st_ino, stat.st_mtime_ns, stat.st_size


def resolve_rollout(value):
    path = Path(value)
    if path.is_file():
        return path
    if path.suffix == ".jsonl":
        archive = path.with_suffix(".jsonl.zst")
        if archive.is_file():
            return archive
    raise FileNotFoundError("当前聊天记录及同名压缩归档不可读，不能沿用旧轮次状态")


def logical_path(path):
    return str(path.with_suffix("")) if path.name.endswith(".jsonl.zst") else str(path)


@lru_cache(maxsize=2)
def decoded_archive(path, expected):
    if signature(path) != expected:
        raise ValueError("压缩聊天记录正在变化，稍后重试")
    if expected[2] > MAX_ARCHIVE_BYTES:
        raise ValueError("压缩聊天记录超过读取上限")
    binary = shutil.which("zstd")
    if not binary:
        raise ValueError("读取压缩聊天记录需要本机 zstd 命令；当前状态待核验")
    expired = threading.Event()
    with subprocess.Popen([binary, "--decompress", "--stdout", "--quiet", "--memory=128MB", "--", str(path)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as process:
        def cancel():
            expired.set()
            try:
                process.kill()
            except ProcessLookupError:
                pass

        timer = threading.Timer(DECODE_TIMEOUT, cancel)
        timer.daemon = True
        timer.start()
        try:
            content = process.stdout.read(MAX_DECODED_BYTES + 1)
            if len(content) > MAX_DECODED_BYTES:
                raise ValueError("解压后聊天记录超过读取上限")
            code = process.wait()
            if expired.is_set():
                raise ValueError("读取压缩聊天记录超时")
            if code:
                raise ValueError("压缩聊天记录损坏或解压失败，当前状态待核验")
        finally:
            timer.cancel()
            if process.poll() is None:
                process.kill()
            process.wait()
    if signature(path) != expected:
        raise ValueError("压缩聊天记录正在变化，稍后重试")
    return content


@contextmanager
def open_rollout(path):
    path = Path(path)
    if path.suffix == ".zst":
        with io.BytesIO(decoded_archive(path, signature(path))) as stream:
            yield stream
    else:
        with path.open("rb") as stream:
            yield stream

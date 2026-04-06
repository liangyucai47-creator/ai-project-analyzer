"""任务执行器 — 后台线程运行分析，通过事件队列推送进度"""
import threading
import queue
import time
import traceback
from services.analyzer_service import run_analysis
from models.database import get_db_ctx, init_db

# 全局事件队列（每个任务一个）
_task_queues: dict[int, queue.Queue] = {}
_task_threads: dict[int, threading.Thread] = {}
_lock = threading.Lock()


def start_analysis(repo_name: str) -> int:
    """启动后台分析任务，立即返回 task_id"""
    init_db()

    # 创建任务记录
    with get_db_ctx() as conn:
        cursor = conn.execute("INSERT INTO tasks (repo_name, status) VALUES (?, 'running')", (repo_name,))
        task_id = cursor.lastrowid

    # 创建事件队列
    q = queue.Queue()
    with _lock:
        _task_queues[task_id] = q

    # 后台线程执行（run_analysis 内部不再创建任务）
    def _run():
        try:
            tid = run_analysis(repo_name, progress_queue=q, task_id=task_id)
            q.put({"type": "done", "agent": "system", "message": f"分析完成", "task_id": tid})
        except Exception as e:
            with get_db_ctx() as conn:
                conn.execute("UPDATE tasks SET status = 'failed', error_msg = ?, finished_at = CURRENT_TIMESTAMP WHERE id = ?",
                           (str(e)[:500], task_id))
            q.put({"type": "error", "agent": "system", "message": f"分析失败: {str(e)[:200]}"})
        finally:
            q.put(None)  # 信号结束

    t = threading.Thread(target=_run, daemon=True)
    with _lock:
        _task_threads[task_id] = t
    t.start()

    return task_id


def get_task_queue(task_id: int) -> queue.Queue | None:
    """获取任务的事件队列"""
    with _lock:
        return _task_queues.get(task_id)


def cleanup_task(task_id: int):
    """清理已完成的任务资源"""
    with _lock:
        _task_queues.pop(task_id, None)
        _task_threads.pop(task_id, None)

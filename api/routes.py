from flask import Blueprint, request, jsonify, Response
import json as json_mod
from models.database import get_db_ctx

api_bp = Blueprint("api", __name__)


@api_bp.route("/analyze", methods=["POST"])
def analyze():
    """触发分析任务（异步，立即返回 task_id）"""
    data = request.get_json()
    repo_name = data.get("repo_name", "").strip()

    if not repo_name:
        return jsonify({"error": "repo_name is required"}), 400

    try:
        from services.task_executor import start_analysis
        task_id = start_analysis(repo_name)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    return jsonify({"task_id": task_id, "status": "running", "repo_name": repo_name}), 202


@api_bp.route("/compare", methods=["POST"])
def compare():
    """批量分析多个仓库并返回对比结果（同步）"""
    data = request.get_json()
    repos = data.get("repos", [])

    if not repos or len(repos) < 2:
        return jsonify({"error": "至少需要 2 个仓库"}), 400
    if len(repos) > 5:
        return jsonify({"error": "最多支持 5 个仓库对比"}), 400

    results = []
    for repo in repos:
        repo = repo.strip()
        if not repo:
            continue
        try:
            from services.analyzer_service import run_analysis
            tid = run_analysis(repo)
            with get_db_ctx() as conn:
                ev = conn.execute(
                    "SELECT verdict, score, summary FROM evaluations WHERE task_id = ?", (tid,)
                ).fetchone()
                val = conn.execute(
                    "SELECT passed, score as val_score FROM demo_validations WHERE task_id = ?", (tid,)
                ).fetchone()
                tu = conn.execute(
                    "SELECT total_tokens, estimated_cost FROM token_usage WHERE task_id = ?", (tid,)
                ).fetchone()

            results.append({
                "repo": repo,
                "task_id": tid,
                "verdict": dict(ev)["verdict"] if ev else None,
                "score": dict(ev)["score"] if ev else None,
                "summary": dict(ev)["summary"] if ev else None,
                "demo_passed": dict(val)["passed"] if val else None,
                "demo_score": dict(val)["val_score"] if val else None,
                "tokens": dict(tu)["total_tokens"] if tu else None,
                "cost": dict(tu)["estimated_cost"] if tu else None,
            })
        except Exception as e:
            results.append({"repo": repo, "error": str(e)[:200]})

    # 按评分排序
    results.sort(key=lambda x: x.get("score") or 0, reverse=True)

    return jsonify({"repos": len(repos), "results": results})


@api_bp.route("/tasks", methods=["GET"])
def list_tasks():
    """获取任务列表"""
    with get_db_ctx() as conn:
        rows = conn.execute(
            "SELECT id, repo_name, status, created_at, finished_at FROM tasks ORDER BY id DESC"
        ).fetchall()

    tasks = [dict(row) for row in rows]
    return jsonify({"tasks": tasks})


@api_bp.route("/report/<int:task_id>", methods=["GET"])
def get_report(task_id):
    """获取分析报告"""
    with get_db_ctx() as conn:
        task = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not task:
            return jsonify({"error": "Task not found"}), 404

        reports = conn.execute(
            "SELECT agent_name, content, token_usage, duration_sec, created_at FROM agent_reports WHERE task_id = ?",
            (task_id,),
        ).fetchall()

        evaluation = conn.execute(
            "SELECT * FROM evaluations WHERE task_id = ?", (task_id,)
        ).fetchone()

        validation = conn.execute(
            "SELECT passed, score, checks_json FROM demo_validations WHERE task_id = ?",
            (task_id,),
        ).fetchone()

        token_usage = conn.execute(
            "SELECT model, total_tokens, prompt_tokens, completion_tokens, successful_requests, estimated_cost FROM token_usage WHERE task_id = ?",
            (task_id,),
        ).fetchone()

    return jsonify({
        "task": dict(task),
        "reports": [dict(r) for r in reports],
        "evaluation": dict(evaluation) if evaluation else None,
        "validation": dict(validation) if validation else None,
        "token_usage": dict(token_usage) if token_usage else None,
    })


@api_bp.route("/demo/<int:task_id>/download", methods=["GET"])
def download_demo(task_id):
    """下载 MVP Demo"""
    import zipfile
    import os
    from flask import send_file
    from config import DEMO_DIR

    demo_path = os.path.join(DEMO_DIR, str(task_id))
    zip_path = os.path.join(DEMO_DIR, f"demo-{task_id}.zip")

    if not os.path.exists(demo_path):
        return jsonify({"error": "Demo not found"}), 404

    # 打包为 ZIP
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, files in os.walk(demo_path):
            for file in files:
                file_path = os.path.join(root, file)
                arcname = os.path.relpath(file_path, demo_path)
                zf.write(file_path, arcname)

    return send_file(zip_path, as_attachment=True, download_name=f"demo-{task_id}.zip")


@api_bp.route("/stats", methods=["GET"])
def stats():
    """统计数据"""
    with get_db_ctx() as conn:
        total = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        done = conn.execute("SELECT COUNT(*) FROM tasks WHERE status = 'done'").fetchone()[0]
        failed = conn.execute("SELECT COUNT(*) FROM tasks WHERE status = 'failed'").fetchone()[0]
        avg_duration = conn.execute(
            "SELECT AVG(finished_at - created_at) FROM tasks WHERE status = 'done' AND finished_at IS NOT NULL"
        ).fetchone()[0] or 0

        verdicts = conn.execute(
            "SELECT verdict, COUNT(*) as cnt FROM evaluations GROUP BY verdict"
        ).fetchall()

        # Token 用量统计
        token_stats = conn.execute("""
            SELECT COUNT(*) as task_count,
                   SUM(total_tokens) as total_tokens,
                   SUM(prompt_tokens) as prompt_tokens,
                   SUM(completion_tokens) as completion_tokens,
                   SUM(successful_requests) as total_requests,
                   SUM(estimated_cost) as total_cost,
                   AVG(estimated_cost) as avg_cost
            FROM token_usage
        """).fetchone()

        # 每日用量
        daily = conn.execute("""
            SELECT DATE(created_at) as date,
                   SUM(total_tokens) as tokens,
                   SUM(estimated_cost) as cost,
                   COUNT(*) as tasks
            FROM token_usage
            GROUP BY DATE(created_at)
            ORDER BY date DESC
            LIMIT 7
        """).fetchall()

    ts = dict(token_stats) if token_stats else {}

    return jsonify({
        "total_tasks": total,
        "done_tasks": done,
        "failed_tasks": failed,
        "avg_duration_sec": round(avg_duration, 1) if avg_duration else 0,
        "verdict_distribution": {dict(v)["verdict"]: dict(v)["cnt"] for v in verdicts},
        "token_usage": {
            "total_tokens": ts.get("total_tokens", 0) or 0,
            "prompt_tokens": ts.get("prompt_tokens", 0) or 0,
            "completion_tokens": ts.get("completion_tokens", 0) or 0,
            "total_requests": ts.get("total_requests", 0) or 0,
            "total_cost_yuan": round(ts.get("total_cost", 0) or 0, 4),
            "avg_cost_yuan": round(ts.get("avg_cost", 0) or 0, 4),
        },
        "daily_usage": [dict(d) for d in daily],
    })


@api_bp.route("/progress/<int:task_id>", methods=["GET"])
def progress_stream(task_id):
    """SSE 实时进度推送"""
    from services.task_executor import get_task_queue, cleanup_task

    q = get_task_queue(task_id)
    if not q:
        return jsonify({"error": "Task not found or already completed"}), 404

    def generate():
        try:
            while True:
                event = q.get(timeout=120)
                if event is None:
                    yield f"data: {json_mod.dumps({'type': 'end'})}\n\n"
                    break
                yield f"data: {json_mod.dumps(event)}\n\n"
        except Exception:
            yield f"data: {json_mod.dumps({'type': 'end'})}\n\n"
        finally:
            cleanup_task(task_id)

    return Response(generate(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

"""GitHub API 工具 — CrewAI Tool 格式"""
import requests
from diskcache import Cache
from crewai.tools import BaseTool
from pydantic import BaseModel, Field
from config import GITHUB_TOKEN, CACHE_DIR

cache = Cache(CACHE_DIR)

HEADERS = {}
if GITHUB_TOKEN:
    HEADERS["Authorization"] = f"token {GITHUB_TOKEN}"
HEADERS["Accept"] = "application/vnd.github.v3+json"


class SearchRepoInput(BaseModel):
    repo_name: str = Field(..., description="GitHub 仓库名称，如 'langchain-ai/langchain'")


class SearchRepoTool(BaseTool):
    name: str = "search_repo"
    description: str = "搜索 GitHub 仓库的基础信息（star/fork/license/语言等）。输入格式：owner/repo"
    args_schema: type = SearchRepoInput

    def _run(self, repo_name: str) -> str:
        cache_key = f"repo:{repo_name}"
        result = cache.get(cache_key)
        if result:
            return result

        if "/" not in repo_name:
            url = f"https://api.github.com/search/repositories?q={repo_name}&per_page=1"
            resp = requests.get(url, headers=HEADERS, timeout=15)
            resp.raise_for_status()
            data = resp.json()
            if not data.get("items"):
                return f"Repository '{repo_name}' not found"
            repo = data["items"][0]
        else:
            url = f"https://api.github.com/repos/{repo_name}"
            resp = requests.get(url, headers=HEADERS, timeout=15)
            if resp.status_code == 404:
                return f"Repository '{repo_name}' not found"
            resp.raise_for_status()
            repo = resp.json()

        result = (
            f"名称: {repo.get('full_name', repo_name)}\n"
            f"描述: {repo.get('description', 'N/A')}\n"
            f"Stars: {repo.get('stargazers_count', 0)}\n"
            f"Forks: {repo.get('forks_count', 0)}\n"
            f"Watchers: {repo.get('watchers_count', 0)}\n"
            f"Open Issues: {repo.get('open_issues_count', 0)}\n"
            f"License: {(repo.get('license') or {}).get('spdx_id', 'Unknown')}\n"
            f"主语言: {repo.get('language', 'Unknown')}\n"
            f"创建时间: {repo.get('created_at', 'N/A')}\n"
            f"最后更新: {repo.get('updated_at', 'N/A')}\n"
            f"最后推送: {repo.get('pushed_at', 'N/A')}\n"
            f"Topics: {', '.join(repo.get('topics', [])) or 'N/A'}\n"
            f"Homepage: {repo.get('homepage', 'N/A')}\n"
            f"大小: {repo.get('size', 0)} KB\n"
        )

        cache.set(cache_key, result, expire=3600)
        return result


class FetchReadmeInput(BaseModel):
    repo_name: str = Field(..., description="GitHub 仓库名称，如 'langchain-ai/langchain'")


class FetchReadmeTool(BaseTool):
    name: str = "fetch_readme"
    description: str = "获取 GitHub 仓库的 README 内容。输入格式：owner/repo"
    args_schema: type = FetchReadmeInput

    def _run(self, repo_name: str) -> str:
        cache_key = f"readme:{repo_name}"
        result = cache.get(cache_key)
        if result is not None:
            return result

        headers = {**HEADERS, "Accept": "application/vnd.github.raw+json"}
        resp = requests.get(
            f"https://api.github.com/repos/{repo_name}/readme",
            headers=headers, timeout=15
        )
        if resp.status_code == 404:
            result = "(No README found)"
        else:
            resp.raise_for_status()
            result = resp.text[:15000]

        cache.set(cache_key, result, expire=3600)
        return result


class FetchIssuesInput(BaseModel):
    repo_name: str = Field(..., description="GitHub 仓库名称")
    limit: int = Field(default=20, description="返回数量")


class FetchIssuesTool(BaseTool):
    name: str = "fetch_issues"
    description: str = "获取 GitHub 仓库最近的 Issues。输入仓库名称和数量"
    args_schema: type = FetchIssuesInput

    def _run(self, repo_name: str, limit: int = 20) -> str:
        cache_key = f"issues:{repo_name}:{limit}"
        result = cache.get(cache_key)
        if result is not None:
            return result

        resp = requests.get(
            f"https://api.github.com/repos/{repo_name}/issues",
            headers=HEADERS,
            params={"state": "all", "per_page": limit, "sort": "updated", "direction": "desc"},
            timeout=15
        )
        resp.raise_for_status()
        issues = resp.json()

        lines = [f"最近 {len(issues)} 个 Issues:\n"]
        for i in issues:
            labels = ", ".join(l["name"] for l in i.get("labels", []))
            lines.append(f"#{i['number']} [{i['state']}] {i['title']} (labels: {labels or 'none'}, {i['created_at'][:10]})")

        result = "\n".join(lines)
        cache.set(cache_key, result, expire=1800)
        return result


class FetchReleasesInput(BaseModel):
    repo_name: str = Field(..., description="GitHub 仓库名称")
    limit: int = Field(default=5, description="返回数量")


class FetchReleasesTool(BaseTool):
    name: str = "fetch_releases"
    description: str = "获取 GitHub 仓库最近的 Releases。输入仓库名称和数量"
    args_schema: type = FetchReleasesInput

    def _run(self, repo_name: str, limit: int = 5) -> str:
        cache_key = f"releases:{repo_name}:{limit}"
        result = cache.get(cache_key)
        if result is not None:
            return result

        resp = requests.get(
            f"https://api.github.com/repos/{repo_name}/releases",
            headers=HEADERS,
            params={"per_page": limit},
            timeout=15
        )
        if resp.status_code == 404:
            result = "(No releases found)"
        else:
            resp.raise_for_status()
            releases = resp.json()
            lines = [f"最近 {len(releases)} 个 Releases:\n"]
            for r in releases:
                body = (r.get("body") or "")[:200].replace("\n", " ")
                lines.append(f"{r['tag_name']}: {r.get('name', 'N/A')} ({r['published_at'][:10]}) - {body}")

            result = "\n".join(lines)

        cache.set(cache_key, result, expire=1800)
        return result


class FetchLanguagesInput(BaseModel):
    repo_name: str = Field(..., description="GitHub 仓库名称")


class FetchLanguagesTool(BaseTool):
    name: str = "fetch_languages"
    description: str = "获取 GitHub 仓库的语言构成。输入仓库名称"
    args_schema: type = FetchLanguagesInput

    def _run(self, repo_name: str) -> str:
        # 先获取 repo 信息拿到 languages_url
        cache_key = f"langs:{repo_name}"
        result = cache.get(cache_key)
        if result is not None:
            return result

        resp = requests.get(
            f"https://api.github.com/repos/{repo_name}",
            headers=HEADERS, timeout=15
        )
        if resp.status_code == 404:
            return f"Repository '{repo_name}' not found"
        resp.raise_for_status()
        repo = resp.json()
        lang_url = repo.get("languages_url")
        if not lang_url:
            result = "No language data available"
            cache.set(cache_key, result, expire=3600)
            return result

        resp2 = requests.get(lang_url, headers=HEADERS, timeout=15)
        resp2.raise_for_status()
        langs = resp2.json()

        if not langs:
            result = "No language data available"
        else:
            total = sum(langs.values())
            lines = [f"语言构成 (总计 {total} bytes):\n"]
            for lang, size in sorted(langs.items(), key=lambda x: -x[1]):
                pct = round(size / total * 100, 1)
                lines.append(f"  {lang}: {pct}%")
            result = "\n".join(lines)

        cache.set(cache_key, result, expire=3600)
        return result


class FetchFileInput(BaseModel):
    repo_name: str = Field(..., description="GitHub 仓库名称，如 'langchain-ai/langchain'")
    path: str = Field(..., description="文件路径，如 'examples/quickstart.py'")
    branch: str = Field(default="main", description="分支名")


class FetchFileTool(BaseTool):
    name: str = "fetch_file"
    description: str = "获取 GitHub 仓库中指定文件的内容。用于读取示例代码、配置文件、入口文件等。输入：仓库名 + 文件路径"
    args_schema: type = FetchFileInput

    def _run(self, repo_name: str, path: str, branch: str = "main") -> str:
        cache_key = f"file:{repo_name}:{branch}:{path}"
        result = cache.get(cache_key)
        if result is not None:
            return result

        headers = {**HEADERS, "Accept": "application/vnd.github.raw+json"}
        resp = requests.get(
            f"https://api.github.com/repos/{repo_name}/contents/{path}?ref={branch}",
            headers=headers, timeout=15
        )
        if resp.status_code == 404:
            result = f"(File not found: {path})"
        elif resp.status_code == 403:
            result = f"(Rate limited or forbidden: {path})"
        else:
            resp.raise_for_status()
            result = resp.text[:20000]

        cache.set(cache_key, result, expire=3600)
        return result


class ListRepoTreeInput(BaseModel):
    repo_name: str = Field(..., description="GitHub 仓库名称")
    path: str = Field(default="", description="目录路径，根目录留空")


class ListRepoTreeTool(BaseTool):
    name: str = "list_repo_tree"
    description: str = "列出 GitHub 仓库指定目录下的文件和文件夹。用于发现项目结构、找到示例代码位置。输入：仓库名 + 目录路径（可选）"
    args_schema: type = ListRepoTreeInput

    def _run(self, repo_name: str, path: str = "") -> str:
        cache_key = f"tree:{repo_name}:{path}"
        result = cache.get(cache_key)
        if result is not None:
            return result

        url = f"https://api.github.com/repos/{repo_name}/contents/{path}" if path else f"https://api.github.com/repos/{repo_name}/contents/"
        resp = requests.get(url, headers=HEADERS, timeout=15)
        if resp.status_code == 404:
            return f"(Path not found: {path or '/'})"
        resp.raise_for_status()

        items = resp.json()
        lines = [f"目录: {path or '/'}\n"]
        for item in items:
            icon = "📁" if item["type"] == "dir" else "📄"
            size = f" ({item['size']}B)" if item["type"] == "file" else ""
            lines.append(f"  {icon} {item['name']}{size}")

        result = "\n".join(lines)
        cache.set(cache_key, result, expire=1800)
        return result


# 导出实例
search_repo = SearchRepoTool()
fetch_readme = FetchReadmeTool()
fetch_issues = FetchIssuesTool()
fetch_releases = FetchReleasesTool()
fetch_languages = FetchLanguagesTool()
fetch_file = FetchFileTool()
list_repo_tree = ListRepoTreeTool()

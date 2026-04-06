# 2026-04-06 项目分析团队 - 已知问题与优化方向

## P0（必须修）

### 1. 验证器临时文件未清理
- yt-dlp 下载了 11MB mp4 到 storage/demos/，被 git 追踪
- 修复：验证完后删除非代码文件（mp4/webm/json 等），保留 app.py/requirements.txt/Dockerfile/docker-compose.yml/README.md/run_output.txt

### 2. 路径/URL 类环境变量不应 mock
- OUTPUT_DIR 被 mock 成 test_value_for_validation，碰巧没报错但不正确
- 当前 _URL_VARS 列表太少，需加 OUTPUT_DIR/DATA_DIR/CACHE_DIR/UPLOAD_DIR/DB_PATH 等

## P1（应该修）

### 3. 场景设计不稳定
- mem0 三次跑出三个不同场景（市场数据/客服偏好/情感分析），缺乏一致性
- 修复：给 Scenario Designer 加 few-shot 示例，约束输出格式

### 4. LLM 依赖项目缺少降级模式
- mem0 依赖 OpenAI embedding，Moonshot Key 不兼容，Demo 卡住
- 修复：要求 MVP Generator 生成 try/except 包裹，无真实 Key 时用 mock 数据展示流程
- 或者：验证器检测到 LLM 调用失败时自动降级

## P2（优化）

### 5. 自动修复 ROI 低
- 3 次自动修复全部失败/超时，白花 token
- 修复：只对简单错误触发（语法错误、import 错误），复杂错误跳过

### 6. 成本偏高
- yt-dlp 纯下载工具 ¥0.64/53K tokens，Researcher 读了大量无关信息
- 修复：限制 Researcher 工具调用次数，Analyst 用更短 prompt

## 已解决

- ~~mem0 Moonshot temperature 兼容~~ → prompt 加规则
- ~~环境变量 mock 假 Key~~ → 注入真实 .env
- ~~run_output.txt 不保存~~ → 已保存
- ~~4 Agent 缺场景设计~~ → 5 Agent

# Langflow MVP Demo Dockerfile
FROM python:3.11-slim

# 设置工作目录
WORKDIR /app

# 安装系统依赖
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    curl \
    && rm -rf /var/lib/apt/lists/*

# 安装 uv
RUN pip install uv

# 复制依赖文件
COPY requirements.txt .

# 安装 Python 依赖
RUN uv pip install --system -r requirements.txt

# 复制应用代码
COPY app.py .

# 暴露 Langflow 默认端口
EXPOSE 7860

# 设置环境变量
ENV PYTHONUNBUFFERED=1
ENV LANGFLOW_API_URL=http://127.0.0.1:7860

# 启动脚本：先启动 Langflow 服务，然后运行 Demo
COPY <<'EOF' /app/start.sh
#!/bin/bash
set -e

# 后台启动 Langflow 服务
echo "🚀 启动 Langflow 服务..."
uv run langflow run --host 0.0.0.0 --port 7860 &
LANGFLOW_PID=$!

# 等待服务就绪
sleep 5

# 运行 Demo
echo "🎯 运行 Demo..."
python app.py

# 保持容器运行
wait $LANGFLOW_PID
EOF

RUN chmod +x /app/start.sh

CMD ["/app/start.sh"]

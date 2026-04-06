# 使用 Python 3.11 作为基础镜像
FROM python:3.11-slim

# 安装系统依赖（ffmpeg 是 yt-dlp 的强依赖，用于合并音视频）
RUN apt-get update && apt-get install -y \
    ffmpeg \
    gcc \
    curl \
    && rm -rf /var/lib/apt/lists/*

# 设置工作目录
WORKDIR /app

# 复制依赖文件并安装 Python 包
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 复制应用代码
COPY app.py .

# 创建下载目录
RUN mkdir -p /app/downloads

# 设置环境变量
ENV PYTHONUNBUFFERED=1
ENV OUTPUT_DIR=/app/downloads

# 默认命令
CMD ["python", "app.py"]

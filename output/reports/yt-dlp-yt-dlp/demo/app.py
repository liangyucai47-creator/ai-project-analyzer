#!/usr/bin/env python3
"""
yt-dlp MVP Demo - 下载 YouTube 视频并验证完整性
基于场景规格：下载指定 YouTube 视频并验证下载内容的完整性
"""

import os
import sys
import json
import hashlib
from yt_dlp import YoutubeDL


class ProgressLogger:
    """自定义日志记录器，记录下载进度"""
    def debug(self, msg):
        if msg.startswith('[debug]'):
            pass  # 忽略 debug 信息
        else:
            print(f"INFO: {msg}")
    
    def warning(self, msg):
        print(f"WARNING: {msg}")
    
    def error(self, msg):
        print(f"ERROR: {msg}")


def download_video(url, output_dir="./downloads"):
    """
    下载 YouTube 视频
    :param url: YouTube 视频链接
    :param output_dir: 下载输出目录
    :return: (下载文件路径, 视频信息字典)
    """
    # 确保输出目录存在
    os.makedirs(output_dir, exist_ok=True)
    
    # 配置 yt-dlp 选项
    ydl_opts = {
        # 输出模板：使用视频标题作为文件名
        'outtmpl': os.path.join(output_dir, '%(title)s.%(ext)s'),
        # 下载最佳质量
        'format': 'best',
        # 自定义日志
        'logger': ProgressLogger(),
        # 下载完成后打印信息
        'quiet': False,
        'no_warnings': False,
    }
    
    downloaded_file = None
    info_dict = None
    
    def progress_hook(d):
        """下载进度回调"""
        nonlocal downloaded_file
        if d['status'] == 'finished':
            downloaded_file = d['filename']
            print(f"\n✅ 下载完成: {d['filename']}")
            print(f"   文件大小: {d.get('total_bytes', '未知')} bytes")
    
    ydl_opts['progress_hooks'] = [progress_hook]
    
    print(f"\n🎬 开始下载视频: {url}")
    print("-" * 50)
    
    with YoutubeDL(ydl_opts) as ydl:
        # 提取视频信息（不下载，仅获取信息）
        info_dict = ydl.extract_info(url, download=False)
        
        # 打印视频信息
        print(f"\n📋 视频信息:")
        print(f"   标题: {info_dict.get('title', 'N/A')}")
        print(f"   时长: {info_dict.get('duration', 'N/A')} 秒")
        print(f"   上传者: {info_dict.get('uploader', 'N/A')}")
        print(f"   格式数: {len(info_dict.get('formats', []))}")
        
        # 执行下载
        print(f"\n⬇️  开始下载...")
        ydl.download([url])
    
    return downloaded_file, info_dict


def verify_download(file_path):
    """
    验证下载的视频文件完整性
    :param file_path: 下载的文件路径
    :return: 验证结果字典
    """
    print(f"\n🔍 验证文件完整性...")
    print("-" * 50)
    
    result = {
        'exists': False,
        'size_valid': False,
        'size_bytes': 0,
        'hash_md5': None
    }
    
    # 验证点1: 检查文件是否存在
    if not file_path or not os.path.exists(file_path):
        print(f"❌ 文件不存在: {file_path}")
        return result
    
    result['exists'] = True
    print(f"✅ 文件存在: {file_path}")
    
    # 获取文件大小
    file_size = os.path.getsize(file_path)
    result['size_bytes'] = file_size
    result['size_valid'] = file_size > 0
    
    print(f"   文件大小: {file_size:,} bytes ({file_size / 1024 / 1024:.2f} MB)")
    
    # 验证点2: 检查文件大小是否有效（非空文件）
    if file_size == 0:
        print(f"❌ 文件大小为 0，可能下载失败")
        return result
    
    print(f"✅ 文件大小有效")
    
    # 计算 MD5 哈希（用于完整性校验）
    print(f"\n📝 计算文件哈希...")
    md5_hash = hashlib.md5()
    with open(file_path, 'rb') as f:
        for chunk in iter(lambda: f.read(8192), b''):
            md5_hash.update(chunk)
    
    result['hash_md5'] = md5_hash.hexdigest()
    print(f"   MD5: {result['hash_md5']}")
    
    # 验证文件扩展名
    ext = os.path.splitext(file_path)[1].lower()
    valid_extensions = ['.mp4', '.webm', '.mkv', '.mov', '.avi', '.flv', '.3gp']
    if ext in valid_extensions:
        print(f"✅ 文件扩展名有效: {ext}")
        result['extension_valid'] = True
    else:
        print(f"⚠️  未知的文件扩展名: {ext}")
        result['extension_valid'] = False
    
    return result


def main():
    """主函数"""
    # 从环境变量获取视频 URL，默认使用测试视频
    video_url = os.getenv('VIDEO_URL', 'https://www.youtube.com/watch?v=dQw4w9WgXcQ')
    output_dir = os.getenv('OUTPUT_DIR', './downloads')
    
    print("=" * 60)
    print("🎥 yt-dlp MVP Demo - YouTube 视频下载与验证")
    print("=" * 60)
    print(f"📁 输出目录: {os.path.abspath(output_dir)}")
    print(f"🔗 视频链接: {video_url}")
    
    try:
        # 步骤1-2: 下载视频
        downloaded_file, info = download_video(video_url, output_dir)
        
        # 步骤3-4: 验证下载
        if downloaded_file:
            verification = verify_download(downloaded_file)
            
            # 最终验证结果
            print("\n" + "=" * 60)
            print("📊 验证结果汇总")
            print("=" * 60)
            
            all_passed = (
                verification['exists'] and 
                verification['size_valid'] and 
                verification.get('extension_valid', False)
            )
            
            if all_passed:
                print("✅ 所有验证通过！视频下载成功且完整。")
                print(f"\n📂 下载文件: {downloaded_file}")
                print(f"💾 文件大小: {verification['size_bytes'] / 1024 / 1024:.2f} MB")
            else:
                print("❌ 验证失败！请检查下载过程。")
                sys.exit(1)
            
            # 保存验证报告
            report_path = os.path.join(output_dir, 'verification_report.json')
            report = {
                'video_url': video_url,
                'video_info': {
                    'title': info.get('title'),
                    'duration': info.get('duration'),
                    'uploader': info.get('uploader'),
                },
                'downloaded_file': downloaded_file,
                'verification': verification
            }
            with open(report_path, 'w', encoding='utf-8') as f:
                json.dump(report, f, ensure_ascii=False, indent=2)
            print(f"\n📝 验证报告已保存: {report_path}")
        else:
            print("❌ 下载失败：未获取到下载文件路径")
            sys.exit(1)
            
    except Exception as e:
        print(f"\n❌ 错误: {str(e)}")
        sys.exit(1)


if __name__ == '__main__':
    main()

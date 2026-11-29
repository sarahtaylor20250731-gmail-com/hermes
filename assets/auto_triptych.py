#!/usr/bin/env python3
"""
全自动三联视频生成器 v2
用法: python3 auto_triptych.py <视频文件路径> [标题]
"""
import os
import sys
import subprocess
import json
import re
import argparse
from pathlib import Path

# 配置
BGM_PATH = "/workspaces/hermes/assets/bgm/YTDown.com_YouTube_Runway-Dreams-Chill-Pop-MV-Uplifting-Rom_Media_SOZKhgyEIcY_009_128k.mp3"
BGM_DURATION = 172.486531
FADE_START = BGM_DURATION - 3

def run_cmd(cmd, desc=""):
    """运行命令并返回结果"""
    print(f"  {desc}")
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"  ✗ 错误: {result.stderr[-200:] if result.stderr else 'Unknown'}")
        return False
    return True

def get_video_info(video_path):
    """获取视频信息"""
    cmd = f'ffprobe -v quiet -print_format json -show_format -show_streams "{video_path}"'
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if result.returncode != 0:
        return None
    try:
        data = json.loads(result.stdout)
        video_stream = next((s for s in data['streams'] if s['codec_type'] == 'video'), None)
        if not video_stream:
            return None
        format_info = data['format']
        fps = eval(video_stream['avg_frame_rate'])
        return {
            'width': int(video_stream['width']),
            'height': int(video_stream['height']),
            'duration': float(format_info['duration']),
            'fps': fps,
            'codec': video_stream['codec_name']
        }
    except Exception as e:
        print(f"  ✗ 解析失败: {e}")
        return None

def detect_content_box(video_path):
    """用 cropdetect 量竖版内容的真实边界（非黑像素的包围盒）。
    返回 (x, y, w, h)，失败返回 None。seg3 实测 1920x1080 源片：
    内容 x=655..1262（cropdetect 报 656..1263），各帧边界恒定。"""
    cmd = (
        f'ffmpeg -hide_banner -v info -i "{video_path}" '
        f'-vf cropdetect=limit=24:round=2:reset=0 -frames:v 60 -f null -'
    )
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    boxes = re.findall(r'crop=(\d+):(\d+):(\d+):(\d+)', result.stderr)
    if not boxes:
        return None
    w, h, x, y = map(int, boxes[-1])
    return x, y, w, h


def generate_triptych(video_path, output_path):
    """生成三联视频"""
    info = get_video_info(video_path)
    if not info:
        print("  ✗ 无法获取视频信息")
        return False
    
    w, h = info['width'], info['height']
    aspect = w / h
    print(f"  分辨率: {w}x{h}, 宽高比: {aspect:.2f}")
    
    if aspect > 1.3:
        # 横屏视频是竖版内容 + 左右黑边：先量竖版内容的真实边界（cropdetect），
        # 再按面板 640:1080 的宽高比在内容条内裁，保证裁出的竖条全是内容、不带黑边。
        # 取 16 的倍数宽，使 scale 到 640 宽时高恰好为 1080（不垫黑、不留缝）。
        # seg3：内容条 656..1263，内收 2px 后裁 592x999 @ (664, 40)。
        box = detect_content_box(video_path)
        if box:
            bx, by, bw, bh = box
            inset = 2
            ix, iy = bx + inset, by + inset
            iw, ih = bw - 2 * inset, bh - 2 * inset
            if iw * 1080 > ih * 640:
                # content wider than panel: derive width from height (same as portrait branch)
                crop_w = (ih * 640 // 1080 // 16) * 16
                crop_h = crop_w * 1080 // 640
            else:
                crop_w = (iw // 16) * 16
                crop_h = crop_w * 1080 // 640
            crop_x = ix + (iw - crop_w) // 2
            crop_y = iy + (ih - crop_h) // 2
        else:
            crop_w, crop_h = 640, 1080
            crop_x, crop_y = (w - crop_w) // 2, 0
    else:
        # portrait native: crop sides to panel 640:1080 aspect, avoid top/bottom black bars
        if w * 1080 > h * 640:
            crop_w = (h * 640 // 1080 // 16) * 16
            crop_h = crop_w * 1080 // 640
            crop_x = (w - crop_w) // 2
            crop_y = (h - crop_h) // 2
        else:
            crop_w, crop_h, crop_x, crop_y = w, h, 0, 0
    
    # 等比缩放到640宽
    scale_h = int(640 * crop_h / crop_w)
    
    if scale_h > 1080:
        # 需要裁上下
        offset_y = (scale_h - 1080) // 2
        filter_complex = f"[0:v]crop={crop_w}:{crop_h}:{crop_x}:{crop_y},scale=640:{scale_h},crop=640:1080:0:{offset_y},setsar=1[base];[base]split=3[part1][part2][part3];[part1][part2][part3]hstack=3[tript]"
    else:
        # 需要填上下
        offset_y = (1080 - scale_h) // 2
        filter_complex = f"[0:v]crop={crop_w}:{crop_h}:{crop_x}:{crop_y},scale=640:{scale_h},pad=640:1080:0:{offset_y},setsar=1[base];[base]split=3[part1][part2][part3];[part1][part2][part3]hstack=3[tript]"
    
    cmd = f'ffmpeg -hide_banner -loglevel error -y -stream_loop -1 -i "{video_path}"'
    cmd += f' -filter_complex "{filter_complex}"'
    cmd += f' -map "[tript]" -t {BGM_DURATION}'
    cmd += f' -c:v libx264 -preset medium -crf 20 -pix_fmt yuv420p -aspect 16:9 "{output_path}"'
    
    print(f"  生成三联视频 (预计~15分钟)...")
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    
    if result.returncode == 0 and os.path.exists(output_path):
        size_mb = os.path.getsize(output_path) / 1024 / 1024
        print(f"  ✓ 三联视频完成 ({size_mb:.0f}MB)")
        return True
    else:
        print(f"  ✗ 生成失败")
        if result.stderr:
            print(f"  错误: {result.stderr[-300:]}")
        return False

# Dedicated cover scripts (cover.py design: bilingual title + tagline +
# first-frame photo). The pipeline calls these for the cover PNG and the
# video title card. The built-in simple ffmpeg-drawtext versions were
# removed: they rendered a plain overlay instead of the cover design.
# Keyed by Chinese title; value is (cover script, 1920x1080 title still).
DEDICATED_COVER = {
    "f8b5b4aa4abcdce1dbc2d2bcbe856d2257971e67f690c5434e1e54f8068c4d3d": ("make_zhiai_cover.py", "/tmp/zhiai_title_card_1080.png"),
    "2fd494ba4e4b3173ce1d3a250ed263aaa31446909f32cdd002d3647abd1f5b57": ("make_chulian_cover.py", "/tmp/chulian_title_card_1080.png"),
    "seg2_source_esrgan2x": ("make_xindong_cover.py", "/tmp/xindong_title_card_1080.png"),
    "seg6_source_esrgan2x": ("make_anlian_cover.py", "/tmp/anlian_title_card_1080.png"),
    "seg7_source_esrgan2x": ("make_relian_cover.py", "/tmp/relian_title_card_1080.png"),
    "seg8_source_esrgan2x": ("make_chilian_cover.py", "/tmp/chilian_title_card_1080.png"),
}


def _run_dedicated_cover(video_path):
    """Run the dedicated cover.py script for this video.

    The script writes the cover PNG (1280x720) and the 1920x1080 title
    still (same cover.py design, first-frame photo at t=0). Returns the
    (script, title_still) pair, or (None, None) when the video has no
    dedicated cover script configured. Keyed by video filename stem.
    """
    stem = os.path.splitext(os.path.basename(video_path))[0]
    entry = DEDICATED_COVER.get(stem)
    if not entry:
        print(f"  [x] No dedicated cover script for {stem} (DEDICATED_COVER not configured)")
        return None, None
    script, title_still = entry
    base = os.path.dirname(os.path.abspath(__file__))
    script_path = os.path.join(base, script)
    print(f"  Calling dedicated cover script: {script}")
    result = subprocess.run(
        [sys.executable, script_path],
        capture_output=True, text=True, cwd=base,
    )
    if result.returncode != 0:
        print(f"  [x] cover script failed: {(result.stderr or '')[-300:]}")
        return None, None
    return script, title_still

def generate_title_card(video_path, output_path, cn_title="", en_title="", hero_at=1.5):
    """标题卡: 使用专用 cover.py 设计 (双语标题 + 标语 + 首帧照片 t=0),
    不再使用内置简易 drawtext 版本.
    先调用专用 cover 脚本生成 1920x1080 标题静帧, 再将其循环为 2 秒标题视频.
    (hero_at 已不再使用: 专用设计固定使用源视频首帧 t=0.)"""
    print("    生成标题卡 (专用 cover 设计)...")
    script, title_still = _run_dedicated_cover(video_path)
    if not script:
        return False
    if not os.path.exists(title_still):
        print(f"  ✗ 标题静帧不存在: {title_still}")
        return False
    vf = "fade=t=in:st=0:d=0.4,fade=t=out:st=1.6:d=0.4"
    cmd = (f'ffmpeg -hide_banner -y -loop 1 -i "{title_still}" '
           f'-vf "{vf}" -c:v libx264 -preset medium -crf 20 -pix_fmt yuv420p '
           f'-aspect 16:9 -r 25 -t 2 "{output_path}"')
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if result.returncode == 0 and os.path.exists(output_path):
        print(f"✓ 标题卡完成 (专用 cover 设计)")
        return True
    print(f"✗ 标题卡生成失败: {result.stderr[-200:]}")
    return False


def concat_videos(title_path, triptych_path, output_path):
    """合并视频"""
    print(f"  合并视频...")
    cmd = f'ffmpeg -hide_banner -y -i "{title_path}" -i "{triptych_path}"'
    cmd += f' -filter_complex "[0:v][1:v]concat=n=2:v=1:a=0[v]" -map "[v]"'
    cmd += f' -c:v libx264 -preset medium -crf 20 -pix_fmt yuv420p -aspect 16:9 "{output_path}"'
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if result.returncode == 0 and os.path.exists(output_path):
        print(f"  ✓ 合并完成")
        return True
    print(f"  ✗ 合并失败: {result.stderr[-200:]}")
    return False

def add_bgm(combined_path, output_path):
    """添加BGM"""
    print(f"  添加BGM...")
    cmd = f'ffmpeg -hide_banner -y -i "{combined_path}" -i "{BGM_PATH}"'
    cmd += f' -c:v copy -c:a aac -b:a 192k -t {BGM_DURATION}'
    cmd += f' -af "afade=t=out:st={FADE_START}:d=3"'
    cmd += f' -map 0:v -map 1:a -shortest "{output_path}"'
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if result.returncode == 0 and os.path.exists(output_path):
        print(f"  ✓ BGM添加完成")
        return True
    print(f"  ✗ BGM添加失败: {result.stderr[-200:]}")
    return False

def generate_cover(video_path, cover_path, cn_title="", en_title="", hero_at=1.5):
    """封面: 使用专用 cover.py 脚本生成, 不再使用内置简易 drawtext 版本.
    (hero_at 已不再使用: 专用设计固定使用源视频首帧 t=0.)"""
    print("    生成封面 (专用 cover 设计)...")
    script, title_still = _run_dedicated_cover(video_path)
    if not script:
        return False
    if os.path.exists(cover_path):
        print(f"✓ 封面完成 (专用 cover 设计)")
        return True
    print(f"✗ 封面生成失败: {cover_path} 不存在")
    return False


def upload_to_gofile(file_path):
    """上传到gofile.io"""
    print(f"  上传到 gofile.io...")
    
    # 获取服务器
    result = subprocess.run('curl -s https://api.gofile.io/servers', shell=True, capture_output=True, text=True)
    try:
        servers = json.loads(result.stdout).get('data', {}).get('servers', [])
        server = servers[0]['name'] if servers else 'store-eu-par-4'
    except:
        server = 'store-eu-par-4'
    
    # 上传
    cmd = f'curl -s --max-time 600 -F "file=@{file_path}" "https://{server}.gofile.io/contents/uploadfile"'
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    
    try:
        data = json.loads(result.stdout)
        url = data.get('data', {}).get('downloadPage', '')
        if url:
            print(f"  ✓ 上传完成: {url}")
            return url
    except:
        pass
    
    print(f"  ✗ 上传失败")
    return None

def main():
    parser = argparse.ArgumentParser(description='全自动三联视频生成器')
    parser.add_argument('video', help='视频文件路径')
    parser.add_argument('--title', default='', help='中文标题（2-4字）')
    parser.add_argument('--title-en', default='Runway Dreams', help='英文标题')
    parser.add_argument('--hero-at', type=float, default=1.5, help='封面/标题卡取帧时间点（秒）')
    parser.add_argument('--reuse-triptych', action='store_true', help='复用已生成的三联中间文件，跳过三联生成')
    
    args = parser.parse_args()
    
    video_path = args.video
    if not os.path.isabs(video_path):
        # 尝试相对路径
        candidates = [
            video_path,
            f"new videos/{video_path}",
            f"/workspaces/hermes/assets/{video_path}"
        ]
        for cand in candidates:
            if os.path.exists(cand):
                video_path = cand
                break
    
    if not os.path.exists(video_path):
        print(f"✗ 文件不存在: {video_path}")
        sys.exit(1)
    
    print("="*60)
    print("全自动三联视频生成器 v2")
    print("="*60)
    print(f"视频: {video_path}")
    print(f"标题: {args.title} / {args.title_en}")
    
    # 获取输出目录
    output_dir = os.path.dirname(os.path.abspath(video_path))
    
    # 生成输出文件名
    video_name = Path(video_path).stem
    output_name = f"{video_name}_final"
    
    triptych_path = os.path.join(output_dir, f"{output_name}_triptych.mp4")
    combined_path = os.path.join(output_dir, f"{output_name}_combined.mp4")
    final_path = os.path.join(output_dir, f"{output_name}.mp4")
    cover_path = os.path.join(output_dir, f"cover_{video_name}.png")
    title_path = os.path.join(output_dir, f"{output_name}_title.mp4")
    
    # 生成三联视频（可复用已有中间文件）
    print("\n[1/4] 生成三联视频...")
    reused = False
    if args.reuse_triptych and os.path.exists(triptych_path):
        d = get_video_info(triptych_path)
        if d and d['duration'] >= BGM_DURATION - 0.5:
            print(f"  ✓ 复用已有三联视频 ({d['duration']:.2f}s ≥ BGM {BGM_DURATION:.2f}s)，跳过生成")
            reused = True
        else:
            print("  ⚠ 已有三联时长不足，重新生成...")
    if not reused:
        if not generate_triptych(video_path, triptych_path):
            sys.exit(1)
    
    # 生成标题卡
    print("\n[2/4] 生成标题卡...")
    if not generate_title_card(video_path, title_path, args.title, args.title_en, args.hero_at):
        sys.exit(1)
    
    # 合并
    print("\n[3/4] 合并视频...")
    if not concat_videos(title_path, triptych_path, combined_path):
        sys.exit(1)
    
    # 添加BGM
    print("\n[4/4] 添加BGM...")
    if not add_bgm(combined_path, final_path):
        sys.exit(1)
    
    # 生成封面
    print("\n生成封面...")
    if not generate_cover(video_path, cover_path, args.title, args.title_en, args.hero_at):
        print("  ⚠ 封面生成失败，继续...")
    
    # 上传
    print("\n" + "="*60)
    print("上传到 gofile.io...")
    print("="*60)
    url = upload_to_gofile(final_path)
    cover_url = upload_to_gofile(cover_path)
    
    print("\n" + "="*60)
    print("✓ 完成！")
    print("="*60)
    print(f"视频: {final_path}")
    print(f"封面: {cover_path}")
    if url:
        print(f"视频下载: {url}")
    if cover_url:
        print(f"封面下载: {cover_url}")
    print("="*60)

if __name__ == "__main__":
    main()

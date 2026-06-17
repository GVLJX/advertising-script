import cv2
import numpy as np
import subprocess
import time
import random
import os

# ================= 配置区域 =================
MAX_ADS = 120               # 最多观看广告数（每日上限约15~30，可设大些自动检测停止）
SCREEN_FILE = "screen.png"
TEMPLATE_DIR = "."         # 模板图片所在目录（当前文件夹）
THRESHOLD = 0.8            # 模板匹配阈值，0.75~0.85，太低容易误判
ADB_DEVICE = ""            # 如果只有一台手机，留空即可
# =============================================

def adb_cmd(cmd):
    """执行 ADB 命令"""
    prefix = "adb"
    if ADB_DEVICE:
        prefix += f" -s {ADB_DEVICE}"
    full_cmd = f"{prefix} {cmd}"
    print(f"[CMD] {full_cmd}")
    subprocess.run(full_cmd, shell=True, capture_output=False)

def screencap():
    """截取手机屏幕并保存为 screen.png"""
    try:
        if os.path.exists(SCREEN_FILE):
            os.remove(SCREEN_FILE)
    except Exception as e:
        # 文件被占用时直接覆盖写入
        print(f"[WARN] 删除旧截图失败: {e}, 尝试覆盖写入")
    with open(SCREEN_FILE, 'wb') as f:
        subprocess.run(f"adb exec-out screencap -p", shell=True, stdout=f)
    time.sleep(0.3)

def tap(x, y):
    """点击屏幕（带随机偏移，模拟人手）"""
    offset_x = random.randint(-3, 3)
    offset_y = random.randint(-3, 3)
    adb_cmd(f"shell input tap {x+offset_x} {y+offset_y}")

def back():
    """按返回键"""
    adb_cmd("shell input keyevent 4")

def find_template(template_name, threshold=THRESHOLD):
    """在截图 screen.png 中寻找模板图片，返回中心坐标，未找到返回None"""
    tpl_path = os.path.join(TEMPLATE_DIR, f"{template_name}.png")
    if not os.path.exists(tpl_path):
        return None
    img = cv2.imread(SCREEN_FILE)
    template = cv2.imread(tpl_path)
    if img is None or template is None:
        return None
    # 如果模板比截图大，无法匹配
    if template.shape[0] > img.shape[0] or template.shape[1] > img.shape[1]:
        return None
    res = cv2.matchTemplate(img, template, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, max_loc = cv2.minMaxLoc(res)
    if max_val >= threshold:
        h, w = template.shape[:2]
        cx = max_loc[0] + w // 2
        cy = max_loc[1] + h // 2
        print(f"[FOUND] {template_name} ({cx},{cy}) confidence:{max_val:.2f}")
        return (cx, cy)
    return None

def wait_and_find(template_name, timeout=30, interval=2):
    """循环等待某个模板出现，超时返回 None"""
    start = time.time()
    while time.time() - start < timeout:
        screencap()
        pos = find_template(template_name)
        if pos:
            return pos
        time.sleep(interval)
    return None

def handle_popups():
    """处理可能出现的各种弹窗（更新、活动、应用跳转等），统一尝试关闭"""
    popups = [
        "popup_close",   # 通用弹窗关闭按钮
        "update_close",  # 更新提示关闭
        "cancel",        # 一般“取消”
        "skip",          # “跳过”按钮
        "popup_cancel"   # 第5张：广告中途“是否打开某软件”的取消按钮
    ]
    for pop in popups:
        pos = find_template(pop)
        if pos:
            tap(pos[0], pos[1])
            print(f"关闭弹窗: {pop}")
            time.sleep(1)
            return True
    return False

def main():
    # 检查 ADB 连接
    result = subprocess.run("adb devices", shell=True, capture_output=True, text=True)
    lines = result.stdout.strip().splitlines()
    if len(lines) < 2 or "device" not in result.stdout:
        print("错误：未检测到手机连接。请检查USB调试和授权。")
        return

    print("===== 汽水音乐广告自动观看脚本已启动 =====")
    print("请确保手机屏幕常亮，汽水音乐在前台，并停留在有“看广告解锁”按钮的页面。")
    print("脚本支持处理广告中途的应用跳转弹窗。")

    count = 0
    while count < MAX_ADS:
        # 1. 处理各种弹窗（包括广告中途的“是否打开软件”）
        screencap()
        if handle_popups():
            continue

        # 2. 检查是否已达上限
        if find_template("limit_text", 0.85):
            print("检测到今日广告次数已用完，脚本退出。")
            break

        # 3. 优先点击“再看一个”继续刷
        pos = find_template("continue_ad")
        if pos:
            tap(pos[0], pos[1])
            count += 1
            print(f">>> 开始观看第 {count} 个广告")
            time.sleep(random.uniform(2.5, 4))
            continue

        # 4. 寻找首页的“看广告”入口
        pos = find_template("watch_ad")
        if pos:
            tap(pos[0], pos[1])
            print("点击“看广告”按钮，等待广告加载...")
            time.sleep(random.uniform(5, 7))
            continue

        # 5. 如果上面都没找到，可能广告正在播放，等待“关闭”按钮
        close_pos = wait_and_find("close_ad", timeout=45, interval=2)
        if close_pos:
            tap(close_pos[0], close_pos[1])
            print("广告关闭")
            time.sleep(2)
            continue
        else:
            # 超时处理：可能是互动广告或卡顿，尝试点击屏幕中央或滑动
            print("等待广告结束超时，尝试点击屏幕中央...")
            # 1080x2408 屏幕中央 (540,1204)
            tap(540, 1204)
            time.sleep(1.5)
            screencap()
            if find_template("close_ad"):
                tap(*find_template("close_ad"))
                print("二次点击后关闭广告")
                time.sleep(1.5)
                continue

            # 尝试向上滑动（部分广告需要手势）
            adb_cmd("shell input swipe 540 1800 540 400 300")
            time.sleep(2)
            screencap()
            if find_template("close_ad"):
                tap(*find_template("close_ad"))
                print("滑动后关闭广告")
                time.sleep(1.5)
                continue

            # 仍无效则按返回，可能出现退出确认弹窗
            back()
            time.sleep(1.5)
            screencap()
            pos = find_template("confirm_exit") or find_template("确定")
            if pos:
                tap(pos[0], pos[1])
            time.sleep(2)

        # 随机休息，更像真人操作
        time.sleep(random.uniform(1, 3))

    print(f"脚本运行完毕，总共观看了 {count} 个广告。")

if __name__ == "__main__":
    main()

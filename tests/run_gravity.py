# 중력(12-23): 놓으면 창 윗변이나 작업표시줄 위로 떨어져 착지하고, 창을 따라다니고, 끝에서 걸어 나가면 떨어진다. 창 목록은 가짜로 바꿔 끼운다
import importlib.machinery
import importlib.util
import json
import os
import sys
import tempfile
import time
import types

loader = importlib.machinery.SourceFileLoader("claude_mascot", sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "mascot", "claude_mascot.pyw"))
spec = importlib.util.spec_from_loader("claude_mascot", loader)
cm = importlib.util.module_from_spec(spec)
loader.exec_module(cm)
tmp = tempfile.mkdtemp()
cm.DATA_DIR, cm.USAGE_GLOB, cm.CONFIG_PATH = tmp, os.path.join(tmp, "usage-*.json"), os.path.join(tmp, "mascot.json")
cm.CHARACTERS_DIR = os.path.join(tmp, "characters")
cm.INBOX_DIR = os.path.join(tmp, "inbox")
cm.NOTIFY_PATH = os.path.join(tmp, "notify.json")
cm.SESSIONS_GLOB = os.path.join(tmp, "sessions", "*.json")
cm.Mascot.fetch_status = lambda self: None
cm.Mascot.greet_on_start = lambda self: None
cm.WALK_EVERY_MS = (600_000, 600_000)
cm.MOOD_POLL_MS = 10 ** 7
cm.IDLE_MS = 10 ** 7
cm.WALK_TICK_MS = 15
cm.app_version = lambda: None

windows = {}  # hwnd → [left, top, right, bottom, 최대화], 먼저 넣은 것이 앞
cm.window_rect = lambda hwnd: tuple(windows[hwnd]) if hwnd in windows else None
cm.list_windows = lambda: [(hwnd, *rect) for hwnd, rect in windows.items()]

with open(cm.CONFIG_PATH, "w", encoding="utf-8") as f:
    json.dump({"x": 600, "birthdays": {}}, f)

m = cm.Mascot()
results = []
FOOT = 160 - 8  # 그림 위쪽 끝에서 발까지
left, top, right, bottom = m.work_area()
saved = []
real_save = m.save_config
m.save_config = lambda **values: (saved.append(values), real_save(**values))


def check(name, ok, info=""):
    results.append(bool(ok))
    print("PASS" if ok else "FAIL", name, info, flush=True)


def pump(seconds, until=lambda: False):
    # 타이머를 돌리며 그동안 보인 그림 이름을 모은다
    shown, end = [], time.monotonic() + seconds
    while time.monotonic() < end and not until():
        m.root.update()
        if not shown or shown[-1] != m.shown:
            shown.append(m.shown)
        time.sleep(0.002)
    return shown


ev = lambda x, y: types.SimpleNamespace(x_root=x, y_root=y)
foot = lambda: m.y + FOOT
center = lambda: m.x + m.images["idle_1"].width // 2


def grab(cx, foot_y):
    # 몸 가운데 x, 발 높이가 이 값이 되게 들고 있는다
    image = m.images["drag"]
    x = cx - m.images["idle_1"].width // 2 + round(image.width * cm.DRAG_ANCHOR[0])
    y = foot_y - FOOT + round(cm.HEIGHT * cm.DRAG_ANCHOR[1])
    m.on_press(ev(x + 50, y + 50))
    m.on_drag(ev(x, y))
    return ev(x, y)


def drop(cx, foot_y, seconds=2.5):
    m.on_release(grab(cx, foot_y))
    return pump(seconds, lambda: getattr(m, "falling", None) is None and getattr(m, "landing", None) is None)


def put(cx, hwnd):
    # 창 윗변에 바로 세운다
    drop(cx, windows[hwnd][1])


def reset(**rects):
    m.walking = None
    if m.bubble is not None:
        m.stop_talking(m.bubble)
    m.status = None
    windows.clear()
    windows.update({int(k[1:]): list(v) for k, v in rects.items()})


def walk(direction, distance):
    m.walking = [direction, distance, 0]
    m.walk_tick(m.walking)


def t_land():
    reset(w1=(400, 700, 1000, 1000, False))
    shown = drop(700, 300)
    check("1 창 위 공중에 놓으면 윗변에 선다", foot() == 700, foot())
    check("1 떨어지는 그림 둘이 번갈아, 착지 그림 뒤 평소로", {"fall_1", "fall_2"} <= set(shown) and shown[-3:] == ["land_1", "land_2", m.idle], shown)
    reset()
    drop(700, 300)
    check("2 아래에 창이 없으면 작업표시줄 위", foot() == bottom, (foot(), bottom))
    reset(w1=(400, 700, 1000, 1000, False))
    shown = drop(700, 720)
    check("3 윗변 20px 아래에 놓으면 올라붙는다", foot() == 700 and not any(n.startswith("fall") for n in shown), (foot(), shown))
    drop(700, 740)
    check("3 40px 아래면 지나쳐 떨어진다", foot() == bottom, foot())
    drop(300, 400)
    check("1 창 옆에서는 그 창에 서지 않는다", foot() == bottom, foot())


def t_cover():
    reset(w1=(600, 500, 900, 900, False), w2=(400, 700, 1000, 1000, False))
    drop(500, 300)
    check("4 가려지지 않은 자리면 뒤 창 윗변", foot() == 700, foot())
    drop(700, 550)
    check("4 앞 창에 가려진 윗변에는 안 선다", foot() == bottom, foot())
    reset(w1=(left - 8, 400, right + 8, bottom + 8, True))
    drop(700, 300)
    check("5 최대화된 창은 지나친다", foot() == bottom, foot())
    reset(w1=(400, top + 172, 1000, 900, False), w2=(400, 950, 1000, 1100, False))
    windows[1][1] = top + 151  # 머리 자리가 1px 모자란다
    m.on_release(grab(700, top + FOOT))
    pump(2.5, lambda: getattr(m, "falling", None) is None)
    check("5 머리 자리가 없는 창에는 안 선다", foot() == 950, foot())


def t_follow():
    reset(w1=(400, 700, 1000, 1000, False), w2=(300, 1100, 1200, 1300, False))
    put(700, 1)
    x = m.x
    saved.clear()
    windows[1][:] = [450, 660, 1050, 960, False]
    pump(0.3)
    check("6 창을 옮기면 같은 만큼 따라간다", (m.x, foot()) == (x + 50, 660), (x, m.x, foot()))
    check("12 따라가는 동안에는 저장하지 않는다", not saved, saved)
    windows[1][:] = [350, 680, 1050, 960, False]
    pump(0.3)
    check("6 크기가 바뀌면 위아래만 맞춘다", (m.x, foot()) == (x + 50, 680), (m.x, foot()))
    del windows[1]
    pump(2.5, lambda: foot() == 1100)
    check("7 창이 사라지면 떨어져 다음 창에 선다", foot() == 1100, foot())
    windows.clear()
    windows.update({3: [0, 900, 1500, 1350, False], 2: [300, 1100, 1200, 1300, False]})
    pump(2.5, lambda: foot() == bottom)
    check("7 덮이면 떨어진다", foot() == bottom, foot())
    reset(w1=(400, 700, 1000, 1000, False))
    put(700, 1)
    windows[1][4] = True
    pump(2.5, lambda: foot() == bottom)
    check("7 최대화하면 떨어진다", foot() == bottom, foot())


def t_edge():
    reset(w1=(400, 700, 1000, 1000, False))
    cm.EDGE_FALL_CHANCE = 1
    put(980, 1)
    walk(1, 100)
    pump(2.5, lambda: foot() == bottom)
    check("8 끝에서 떨어지기(확률 1)", foot() == bottom and 1000 <= center() <= 1010, (center(), foot()))
    cm.EDGE_FALL_CHANCE = 0
    put(980, 1)
    walk(1, 100)
    pump(1, lambda: m.walking is None)
    check("8 끝에서 돌아서기(확률 0)", foot() == 700 and center() < 980, (center(), foot()))
    cm.EDGE_FALL_CHANCE = 1
    reset(w1=(right - 600, 700, right + 300, 1000, False))
    put(right - 100, 1)
    walk(1, 200)
    pump(1, lambda: m.walking is None)
    check("9 모니터 끝에서는 떨어지지 않고 돌아선다", foot() == 700 and m.x < right - m.images["idle_1"].width, (m.x, foot()))


def t_catch():
    reset()
    m.on_release(grab(700, 300))
    pump(0.25)
    y = foot()
    m.on_press(ev(700, y - 50))
    held = foot()
    pump(0.2)
    check("10 떨어지는 중에 누르면 멈춘다", 300 < held < bottom and foot() == held, (y, held, foot()))
    m.on_release(ev(700, y - 50))
    pump(2.5, lambda: foot() == bottom)
    check("10 떼면 다시 떨어진다", foot() == bottom, foot())
    reset()
    m.speak(body="떨어져요", duration=10 ** 7)
    m.on_release(grab(700, 400))
    gaps = set()
    end = time.monotonic() + 0.4
    while time.monotonic() < end:
        m.root.update()
        m.root.update_idletasks()
        gaps.add(m.y - m.bubble.winfo_y() - m.bubble.winfo_reqheight())
        time.sleep(0.005)
    check("11 떨어지는 동안 말풍선이 따라온다", m.y + FOOT > 400 and gaps == {4}, (gaps, foot()))
    pump(2.5, lambda: foot() == bottom)


def t_save():
    reset()
    m.on_release(grab(700, 300))
    saved.clear()
    pump(0.25)
    during = list(saved)
    pump(2.5, lambda: foot() == bottom)
    check("12 착지했을 때만 저장한다", not during and any(s.get("y") == m.y and s.get("x") == m.x for s in saved), (during, saved))
    m.status = {"status": {"indicator": "major"}}
    shown = drop(700, 300)
    check("아플 때도 떨어지는 그림, 착지하면 바로 아픈 그림", "fall_1" in shown and shown[-1] == "sick" and "land_1" not in shown, shown)
    reset()
    m.on_release(grab(700, 300))
    pump(0.1)
    m.walk_now()
    check("떨어지는 중에는 걷지 않는다", m.walking is None and foot() < bottom)
    m.hide_window()
    y = m.y
    pump(0.2)
    check("숨기면 멈춘다", m.y == y)
    m.show_window()
    pump(2.5, lambda: foot() == bottom)
    check("다시 보이면 발밑을 확인해 떨어진다", foot() == bottom, foot())


def t_toggle():
    reset()
    m.menu.invoke(m.menu.index("중력"))
    drop(700, 400, 0.3)
    pump(0.3)
    check("13 끄면 놓은 자리에 있다", foot() == 400, foot())
    with open(cm.CONFIG_PATH, encoding="utf-8") as f:
        config = json.load(f)
    check("13 끈 상태와 놓은 자리를 저장", config.get("gravity") is False and config.get("y") == m.y, config)
    m.menu.invoke(m.menu.index("중력"))
    pump(2.5, lambda: foot() == bottom)
    check("13 다시 켜면 떨어진다", foot() == bottom, foot())
    m.on_release(grab(700, 300))
    pump(0.2)
    m.menu.invoke(m.menu.index("중력"))
    y = m.y
    pump(0.2)
    check("13 떨어지는 중에 끄면 그 자리에 멈춘다", m.y == y and y + FOOT < bottom, y)
    m.menu.invoke(m.menu.index("중력"))
    pump(2.5, lambda: foot() == bottom)


def t_lag():
    reset(w1=(400, 900, 1000, 904, False))  # 두께 4px
    m.on_release(grab(700, 300))
    for _ in range(12):
        time.sleep(0.2)
        m.root.update()
        if foot() == 900:
            break
    check("14 틱이 200ms 로 벌어져도 얇은 윗변을 건너뛰지 않는다", foot() == 900, foot())


def run():
    for test in (t_land, t_cover, t_follow, t_edge, t_catch, t_save, t_toggle, t_lag):
        try:
            test()
        except Exception as e:
            check(f"{test.__name__} 예외", False, repr(e))
    print("ALL", "PASS" if results and all(results) else "FAIL", flush=True)
    m.closing = True
    m.finish_quit()


check("처음 켜면 작업표시줄에 발을 붙인다", foot() == bottom, (foot(), bottom))
m.root.after(500, run)
m.root.mainloop()

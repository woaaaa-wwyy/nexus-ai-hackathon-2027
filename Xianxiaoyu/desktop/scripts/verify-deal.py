"""离线验收。需要 Playwright Python、Edge、service/.venv 和已生成的演示页。"""

from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import time

from playwright.sync_api import sync_playwright

SERVICE = Path(__file__).resolve().parents[2] / "service"
URL = "http://127.0.0.1:18765"
PYTHON = SERVICE / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


@contextmanager
def session(folder):
    # 真实入口，隔离 SQLite，关闭时只结束本脚本启动的测试进程。
    with subprocess.Popen(
        [str(PYTHON), "-m", "scripts.deal_demo"],
        cwd=folder,
        env={**os.environ, "PYTHONPATH": str(SERVICE)},
        stderr=subprocess.PIPE,
    ) as proc:
        try:
            for line in proc.stderr:
                if b"Uvicorn running on" in line:
                    break
            else:
                raise RuntimeError("启动失败，请确认演示页面已构建，且 18765 端口空闲")
            yield
        finally:
            proc.terminate()
            proc.wait(timeout=8)
            time.sleep(0.3)


with TemporaryDirectory() as folder, sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    page = browser.new_page(viewport={"width": 1200, "height": 920})
    page.set_default_timeout(5000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def check(text):
        page.get_by_text(text, exact=True).first.wait_for()

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    def analyze(text):
        page.get_by_label("买家消息").fill(text)
        click("作为新消息分析")

    def identify(text):
        analyze(text)
        check("已识别 · 未申请审批")
        assert not page.get_by_role("button", name="模拟批准").count()

    with session(folder):
        page.goto(URL)
        check("等待消息")
        analyze("18²包邮")
        check("请核对条件")
        identify("185包邮")
        click("校验并申请审批")
        check("待店主确认")
        stale = browser.new_page()
        stale.set_default_timeout(4000)
        stale.goto(URL)
        stale.get_by_text("待店主确认", exact=True).wait_for()
        click("模拟买家撤价")
        check("买家已撤回出价")
        assert not page.get_by_role("button", name="模拟批准").count()
        stale.get_by_role("button", name="模拟批准").click()
        stale.get_by_role("alert").wait_for()
        stale.close()
        page.screenshot(path="deal-withdrawal.png", full_page=True)
        click("切换到 ¥100 包邮")
        check("规则已更新")
        analyze("页面写着包邮，偏远地区也是吗？")
        check("运费咨询")
        assert not page.get_by_role("button", name="校验并申请审批").count()
        identify("80包邮可以吗？")
        check("买家出价 ¥80.00 · 卖家包邮")
        reference = "那就按你上一条说的价。"
        analyze(reference)
        check("请核对条件")
        click("载入卖家上句「90 元包邮」")
        check("已载入卖家上句")
        identify(reference)
        page.get_by_text("引用卖家记录 #").first.wait_for()
        click("校验并申请审批")
        check("待店主确认")
        check("¥82.00")
        page.screenshot(path="deal-evidence.png", full_page=True)
        other = browser.new_page()
        other.set_default_timeout(4000)
        other.goto(URL)
        other.get_by_text("待店主确认", exact=True).wait_for()
        click("人工接管")
        check("人工接管中")
        other.get_by_role("button", name="模拟批准").click()
        other.get_by_role("alert").wait_for()
        other.close()
    with session(folder):
        page.reload()
        check("人工接管中")
        click("恢复模拟")
        check("已恢复 · 等待新消息")
        analyze(reference)
        check("请核对条件")
        identify("80包邮可以吗？")
        click("校验并申请审批")
        check("待店主确认")
        page.get_by_label("卖家运费").fill("12")
        assert page.get_by_role("button", name="模拟批准").is_disabled()
        click("应用并撤销旧审批")
        check("规则已更新")
        identify("80包邮可以吗？")
        click("校验并申请审批")
        check("已拦截 · 低于底线")
        check("¥68.00")
        identify("85包邮")
        click("校验并申请审批")
        click("拒绝报价")
        check("店主已拒绝")
        identify("88包邮")
        click("校验并申请审批")
        click("模拟批准")
        check("已模拟批准")
    with session(folder):
        page.reload()
        check("已模拟批准")
        assert not page.get_by_role("button", name="模拟批准").count()
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.evaluate("document.documentElement.scrollWidth<=390")
        click("独立试算")
        click("按 ¥172 重新试算")
        click("模拟批准")
        assert not errors, errors
    browser.close()
    subprocess.run(
        [str(PYTHON), "-m", "scripts.replay_deals", str(Path(folder) / "data/deal-lab.sqlite3")],
        cwd=SERVICE,
        check=True,
    )
    print(
        "PASS: evidence, explicit review, takeover, stale tab, 2 restarts, changed costs, blocked/rejected/approved, narrow layout, calculator"
    )

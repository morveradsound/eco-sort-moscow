"""Минимальные проверки статической версии. Запуск из корня: python3 tests/browser.py."""
import hashlib
from pathlib import Path
from shutil import which

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
V11 = "c95285bd3876882a59788e6d263906c00a8fb5185f44cda76dc6de2eceed1527"
ITEMS = "cup wrap pet can glass tetra bag food receipt battery".split()


def check_width(page):
    assert page.evaluate("""() => document.documentElement.scrollWidth <= innerWidth &&
        [...document.querySelectorAll('.tlcard, .tlcard *')].every(
            el => el.scrollWidth <= el.clientWidth + 1)"""), f"Переполнение: {page.url}"


def check_scale(page, item):
    scale = page.locator(".tlcard")
    if item == "battery":
        expect(scale).to_have_count(0)
        expect(page.get_by_text("Тяжёлые металлы не исчезают")).to_be_visible()
        return
    expect(scale).to_be_visible()
    expect(page.locator(".tlnote").first).to_contain_text("нелинейная")
    parts = page.evaluate("id => ITEMS.find(i => i.id === id).parts", item)
    expect(scale.locator(".tlpart")).to_have_count(len(parts))
    for part in parts:
        row = scale.locator(".tlpart").filter(has_text=part["name"])
        expect(row).to_be_visible()
        expect(row).to_contain_text(page.evaluate("yearsLabel", part["years"]))
    assert scale.evaluate("""list => {
        const rows = [...list.children];
        const times = [...list.querySelectorAll('time')].map(t => parseFloat(t.dateTime.slice(1)));
        return times.length >= 6 && times.every((n,i) => i === 0 || n >= times[i-1])
            && rows.every((r,i) => r.offsetHeight > 0 &&
                (!i || rows[i-1].getBoundingClientRect().bottom <= r.getBoundingClientRect().top));
    }"""), f"Нарушена вертикальная шкала: {item}"


def check_app(browser, width):
    page = browser.new_page(viewport={"width": width, "height": 760}, is_mobile=True, has_touch=True)
    page.set_default_timeout(5000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    # Даём странице обычный URL для History API без сетевого запроса.
    url = "https://app.test/index.html"
    page.route(url, lambda route: route.fulfill(path=ROOT / "index.html"))
    page.goto(url)
    heading = page.locator("h1")
    expect(heading).to_have_text("Сортировка мусора")
    check_width(page)
    page.locator('[data-route="catalog"]').click()
    expect(heading).to_have_text("Куда выбрасывать")
    check_width(page)
    for item in ITEMS:
        button = page.locator(f'[data-open="{item}"]')
        title = button.locator(".item-name").inner_text()
        button.click()
        expect(heading).to_have_text(title)
        expect(page.locator(".verdict")).to_be_visible()
        check_scale(page, item)
        check_width(page)
        page.locator("#back").click()
        expect(heading).to_have_text("Куда выбрасывать")
        expect(button).to_be_visible()
    page.locator("#back").click()
    expect(heading).to_have_text("Сортировка мусора")
    assert not errors, errors
    page.close()
    print(f"{width} px: 10 карточек, 9 шкал и возврат — OK")


if __name__ == "__main__":
    assert hashlib.sha256((ROOT / "Index_V11.html").read_bytes()).hexdigest() == V11, "Изменён V11"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=which("google-chrome") or which("chromium"))
        for width in (320, 390):
            check_app(browser, width)
        browser.close()

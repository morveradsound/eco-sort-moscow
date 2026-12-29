"""Минимальные проверки статической версии. Запуск из корня: python3 tests/browser.py."""
import hashlib
import re
from pathlib import Path
from shutil import which

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
V11 = "c95285bd3876882a59788e6d263906c00a8fb5185f44cda76dc6de2eceed1527"
ITEMS = "cup wrap pet can glass tetra bag food receipt battery".split()


CONTENT = (ROOT / "ITERATION_2_CONTENT.md").read_text(encoding="utf-8")
ECO = "https://eco-pro.ru/regional-operator/ecocenter/"
# Тексты ответов проверяем независимо от реализации карточек.
ANSWERS = dict(re.findall(r"^### \d+\. .*? — (\w+)\n\*\*Куда выбрасывать:\*\* «([^»]+)»", CONTENT, re.M))
ESTIMATES = {
    "cup": ["≈30 лет", "100–500 лет"], "wrap": ["≈6 недель"],
    "pet": ["100–500 лет", "≈450 лет"], "can": ["≈200 лет"], "glass": [],
    "tetra": ["≈2 месяца"], "bag": ["≈6 недель", "≈2 месяца"],
    "food": ["≈2 месяца"], "receipt": ["≈6 недель"],
}


def check_width(page):
    assert page.evaluate("""() => document.documentElement.scrollWidth <= innerWidth &&
        [...document.querySelectorAll('main, main *')].every(el => !el.clientWidth ||
            (el.scrollWidth <= el.clientWidth + 1 && el.scrollHeight <= el.clientHeight + 1))"""), page.url


def check_scale(page, item):
    scale = page.locator(".tlcard")
    if item == "battery":
        expect(scale).to_have_count(0)
        expect(page.get_by_text("Срок здесь не определяет безопасность")).to_be_visible()
        expect(page.get_by_role("link", name="Где сдать батарейки")).to_have_attribute("href", ECO)
        return
    expect(scale).to_be_visible()
    expect(page.locator(".tlnote").first).to_contain_text("Условная нелинейная")
    expect(page.locator(".tlnote").last).to_contain_text("не прогноз для Москвы")
    labels = scale.locator(".tlrow > span").all_inner_texts()
    assert [s for s in labels if s not in ESTIMATES[item]] == [
        "0", "1 год", "20 лет", "80 лет", "100 лет",
        *([] if item == "can" else ["200 лет"]),
        *([] if item == "pet" else ["450 лет"]), "500 лет",
    ]
    assert scale.locator(".tlpart > span").all_inner_texts() == ESTIMATES[item]
    for row in scale.locator(".tlpart").all():
        value = row.locator("span").inner_text()
        if value == "100–500 лет" or item in ("wrap", "bag", "receipt", "tetra"):
            expect(row).to_contain_text("Для сравнения")
        source = "E2" if item == "cup" or value == "100–500 лет" else "E1"
        link = row.locator("a")
        expect(link).to_contain_text(source)
        assert link.get_attribute("href") in next(s for s in CONTENT.splitlines() if s.startswith(f"- **{source}**"))
    if item in ("glass", "pet", "receipt", "tetra"):
        expect(page.locator(".unknown")).to_be_visible()
    expect(scale).to_contain_text("ипотеки")
    expect(scale).to_contain_text("человеческая жизнь")
    assert scale.evaluate("""list => [...list.children].every((r,i,rows) =>
        r.offsetHeight > 0 && (!i || rows[i-1].getBoundingClientRect().bottom
            <= r.getBoundingClientRect().top))"""), f"Пересечение строк: {item}"


def check_topic(page, item):
    page.locator(".cta[data-topic]").click()
    expect(page).to_have_url(re.compile(f"#/learn/{item}$"))
    expect(page.locator("article")).to_be_visible()
    expect(page.get_by_text("Дата проверки — 29.12.2026")).to_be_visible()
    links = page.locator(".sources a").all()
    assert links and all(a.inner_text() and a.get_attribute("href").startswith("https://")
                         and a.get_attribute("href") in CONTENT for a in links)
    if item == "cup":
        expect(page.locator(".place")).to_have_attribute("href", ECO)
    if item == "battery":
        expect(page.locator(".place").last).to_have_attribute("href", "https://gisopvk.ru/")
    check_width(page)
    page.locator("#back").click()
    expect(page).to_have_url(re.compile(f"#/item/{item}$"))
    expect(page.locator(".cta[data-topic]")).to_be_in_viewport()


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
    expect(page.locator(".grid .item")).to_have_count(10)
    for route in ("синий бак", "серый бак", "отдельный сбор"):
        expect(page.locator(".legend")).to_contain_text(route)
    for item in ITEMS:
        button = page.locator(f'[data-open="{item}"]')
        title = button.locator(".item-name").inner_text()
        button.click()
        expect(heading).to_have_text(title)
        expect(page.locator(".verdict")).to_be_visible()
        expect(page.locator(".verdict")).to_have_text(ANSWERS[item] + ".")
        if item == "cup":
            expect(page.locator(".split")).to_contain_text("PP 05")
            expect(page.locator(".place")).to_have_count(0)
        if item == "pet":
            expect(page.locator(".split")).to_contain_text("ПВХ (03)")
        check_scale(page, item)
        check_topic(page, item)
        expect(heading).to_have_text(title)
        check_width(page)
        page.locator("#back").click()
        expect(heading).to_have_text("Куда выбрасывать")
        expect(button).to_be_visible()
    page.locator("#back").click()
    expect(heading).to_have_text("Сортировка мусора")
    page.locator('[data-route="learn"]').click()
    expect(page.locator(".topic")).to_have_count(10)
    check_width(page)
    page.locator('[data-topic="pet"]').click()
    page.locator("#practice").click()
    expect(heading).to_have_text("ПЭТ-бутылка")
    for selector in ("article", ".topics", ".menu"):
        page.locator("#back").click()
        expect(page.locator(selector)).to_be_visible()
    assert not errors, errors
    page.close()
    print(f"{width} px: 10 карточек, 9 шкал, 10 тем и возврат — OK")


if __name__ == "__main__":
    assert hashlib.sha256((ROOT / "Index_V11.html").read_bytes()).hexdigest() == V11, "Изменён V11"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=which("google-chrome") or which("chromium"))
        for width in (320, 390):
            check_app(browser, width)
        browser.close()

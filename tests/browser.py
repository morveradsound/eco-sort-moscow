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
    "cup": ["≈30 лет"], "wrap": ["≈6 недель"],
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
    expect(scale.locator("a")).to_have_count(0)
    assert not re.search(r"\b[A-Z]\d+\b|Учебный ориентир|Морская оценка|Точный состав", scale.inner_text())
    unknown = {
        "cup": "Крышка — срок неизвестен", "pet": "Плёнка — срок неизвестен",
        "glass": "Стекло не биоразлагается", "tetra": "Единого срока для всех слоёв нет",
        "receipt": "Точный срок не установлен",
    }
    if item in unknown:
        expect(scale.locator(":scope > .unknown")).to_have_text(unknown[item])
    if item == "glass":
        expect(scale.locator(".tlrow")).to_have_count(0)
        assert not re.search(r"\d", scale.inner_text())
        return

    expect(scale.locator(".tlcaption")).to_have_text("Нелинейная шкала")
    note = page.locator(".tlnote").inner_text()
    assert note.startswith("Сроки приблизительные") and note.count(".") <= 2
    if item in ("cup", "pet", "tetra"):
        assert "Распад пластика на микропластик не означает его исчезновения" in note
    ticks = scale.locator(".tlrow:not(.tlpart)")
    assert ticks.locator("span").all_inner_texts() == [
        "0", "1 год", "20 лет", "80 лет", "≈400 лет", *(["500 лет"] if item == "pet" else [])
    ]
    assert ticks.locator("div").all_inner_texts()[2:5] == [
        "Ипотека", "Жизнь человека", "Гренландская акула"
    ]
    assert scale.locator(".tlpart > span").all_inner_texts() == ESTIMATES[item]
    for row in scale.locator(".tlpart").all():
        value = row.locator("span").inner_text()
        if value == "100–500 лет" or item in ("wrap", "bag", "receipt", "tetra"):
            expect(row.locator("small")).to_have_text("Для сравнения")
        if item == "food":
            expect(row.locator("small")).to_have_text("Пример")
    if item == "cup":
        expect(scale.locator(".tlpart div")).to_have_text("Стаканчик")
        expect(scale).not_to_contain_text("100–500")
    if item == "pet":
        expect(scale.locator(".tlpart div")).to_have_text(["Для сравненияКрышка PP", "Бутылка"])
    assert scale.locator(".tlscale").evaluate("""list => [...list.children].every((r,i,rows) => {
        const [time, axis, name] = [...r.children].map(c => c.getBoundingClientRect());
        return time.right <= axis.left && axis.right <= name.left &&
            r.offsetHeight > 0 && (!i || rows[i-1].getBoundingClientRect().bottom
            <= r.getBoundingClientRect().top);
    })"""), f"Пересечение строк: {item}"


def check_topic(page, item):
    page.locator(".cta[data-topic]").click()
    expect(page).to_have_url(re.compile(f"#/learn/{item}$"))
    expect(page.locator("article")).to_be_visible()
    expect(page.get_by_text("Дата проверки — 29.12.2026")).to_be_visible()
    links = page.locator(".sources a").all()
    assert links and all(a.inner_text() and a.get_attribute("href").startswith("https://")
                         and a.get_attribute("href") in CONTENT for a in links)
    for value in ESTIMATES.get(item, []):
        source = "E2" if item == "cup" or value == "100–500 лет" else "E1"
        link = page.locator(".sources a").filter(has_text=source + " ·")
        assert link.get_attribute("href") in next(s for s in CONTENT.splitlines() if s.startswith(f"- **{source}**"))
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

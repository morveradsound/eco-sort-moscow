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
    title = page.locator("h1").inner_text()
    page.locator(".cta[data-topic]").click()
    expect(page).to_have_url(re.compile(f"#/learn/{item}$"))
    expect(page.locator("h1")).to_have_text(title)
    chapters = page.locator("article section")
    assert 2 <= chapters.count() <= 3
    for chapter in chapters.all():
        expect(chapter.locator("h2")).to_be_visible()
        paragraphs = chapter.locator("p").all()
        assert paragraphs
        for paragraph in paragraphs:
            expect(paragraph).to_be_visible()
    expect(page.locator(".takeaway h2")).to_have_text("Главное, что стоит запомнить")
    expect(page.locator(".takeaway p")).to_be_visible()
    expect(page.locator("#practice")).to_have_text("Обратно к предмету")
    expect(page.locator("main")).not_to_contain_text("Как читать шкалу")
    expect(page.locator("main")).not_to_contain_text("Повседневные предметы")
    if item in ("wrap", "bag"):
        for phrase in ("пропитка", "Вощёную бумагу", "пергамент", "серый бак"):
            expect(page.locator("article")).to_contain_text(phrase)
    expect(page.locator(".references[open]")).to_have_count(0)
    check_width(page)
    page.locator("summary").click()
    expect(page.get_by_text("Дата проверки — 29.12.2026")).to_be_visible()
    links = page.locator(".sources a").all()
    ids = page.evaluate("id => ITEMS.find(i => i.id === id).sources.split(' ')", item)
    expected = {url for line in CONTENT.splitlines() if any(
        line.startswith(f"- **{key}**") for key in ids) for url in re.findall(r"https://\S+", line)}
    if item not in ("battery", "glass"):
        expected.add("https://doi.org/10.1126/science.aaf1703")
    assert {a.get_attribute("href") for a in links} == expected
    assert all(a.inner_text() and not re.search(r"\b[A-Z]\d+\b", a.inner_text()) for a in links)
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
    directions = page.locator(".directions")
    expect(directions.locator("button")).to_have_count(3)
    expect(directions.locator("strong")).to_have_text([
        "Как работает переработка", "Материалы и маркировка", "Сложные отходы"])
    expect(page.locator("main")).not_to_contain_text("Повседневные предметы")
    assert directions.locator(".primary").bounding_box()["width"] == directions.bounding_box()["width"]
    check_width(page)
    for direction, example in [("recycling", "pet"), ("materials", "wrap"),
                               ("complex", "battery"), ("recycling", "can")]:
        page.locator(f'[data-go="learn/{direction}"]').click()
        expect(page).to_have_url(re.compile(f"#/learn/{direction}$"))
        check_width(page)
        if direction == "complex":
            expect(page.locator('[data-topic="pet"], [data-go="learn/pet01"]')).to_have_count(0)
            expect(page.get_by_text("Мягкие пакеты и плёнка")).to_be_visible()
        if direction == "recycling":
            expect(page.locator(".process .streams b")).to_have_text([
                "Синий бак", "Серый бак", "Отобрали", "Не отобрали"])
            expect(page.locator(".process figcaption")).to_contain_text("Батарейки сдают отдельно")
            expect(page.locator(".references[open]")).to_have_count(0)
            page.locator("summary").click()
            for key in ("M1", "M3"):
                line = next(line for line in CONTENT.splitlines() if line.startswith(f"- **{key}**"))
                href = re.search(r"https://\S+", line)[0]
                expect(page.locator(f'.sources a[href="{href}"]')).to_be_visible()
            check_width(page)
            page.locator("summary").click()
        if direction == "materials":
            expect(page.locator(".chip")).to_have_count(7)
            page.locator('[data-go="learn/pet01"]').click()
            expect(heading).to_have_text("Пластик PET 01")
            check_width(page)
            page.locator("#back").click()
            expect(heading).to_have_text("Материалы и маркировка")
        page.locator(f'[data-topic="{example}"]').click()
        name = heading.inner_text()
        page.locator("summary").click()
        page.locator("#practice").click()
        expect(page.locator(".verdict")).to_be_visible()
        expect(heading).to_have_text(name)
        if example == "pet":
            page.locator('[data-go="learn/pet01"]').click()
            expect(heading).to_have_text("Пластик PET 01")
            page.locator("#back").click()
            expect(page.locator(".verdict")).to_be_visible()
        page.locator("#back").click()
        expect(page.locator(".references[open]")).to_be_visible()
        page.locator("#back").click()
        expect(page).to_have_url(re.compile(f"#/learn/{direction}$"))
        page.locator("#back").click()
        expect(page.locator(".directions")).to_be_visible()
    page.locator("#back").click()
    expect(heading).to_have_text("Сортировка мусора")
    for route in ("quiz", "progress"):
        tile = page.locator(f'[data-route="{route}"]')
        expect(tile).to_be_disabled()
        expect(tile).to_contain_text("Скоро")
    page.locator('[data-route="places"]').click()
    expect(heading).to_have_text("Где сдать")
    check_width(page)
    links = page.locator(".places a")
    destinations = ["https://recycle.mos.ru/", ECO, "https://eco-pro.ru/about/services/bells/",
                    "https://fgisopvk.ru/"]
    expect(links).to_have_count(len(destinations))
    for link, destination in zip(links.all(), destinations):
        expect(link).to_have_attribute("href", destination)
        expect(link).to_have_attribute("rel", "noopener noreferrer")
        # Проверяем переход без сетевых запросов к сторонним сайтам в CI.
        page.context.route(destination, lambda route: route.fulfill(status=200, body="OK"))
        with page.expect_popup() as popup:
            link.click()
        expect(popup.value).to_have_url(destination)
        popup.value.close()
        expect(heading).to_have_text("Где сдать")
    page.locator("#back").click()
    expect(heading).to_have_text("Сортировка мусора")
    for item, control in [("wrap", "#back"), ("bag", "#practice")]:
        page.goto(url + f"#/learn/{item}")
        page.locator(control).click()
        expect(page).to_have_url(re.compile(f"#/item/{item}$"))
        expect(page.locator(".verdict")).to_be_visible()
    assert not errors, errors
    page.close()
    print(f"{width} px: 10 карточек, 9 блоков устойчивости, 10 тем, 3 направления, 4 ссылки, «Скоро» и возврат — OK")


def check_privacy(browser, width):
    context = browser.new_context(viewport={"width": width, "height": 760}, is_mobile=True, has_touch=True)
    page = context.new_page()
    page.set_default_timeout(5000)
    errors, requests = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    clean = "https://morveradsound.github.io/eco-sort-moscow/index.html"
    entry = clean + "?name=PRIVATE&tgWebAppStartParam=PRIVATE"
    target = "https://mc.yandex.ru/watch/116414632"
    expected = target + "?page-url=https%3A%2F%2Fmorveradsound.github.io%2Feco-sort-moscow%2Findex.html"
    context.add_cookies([{"name": "probe", "value": "PRIVATE", "url": target,
                          "sameSite": "None", "secure": True}])
    page.add_init_script("""window.Telegram = {WebApp: {initData: 'PRIVATE',
        initDataUnsafe: {user: {id: 12345678, first_name: 'PRIVATE'}}}};
        localStorage.setItem('test-progress', 'PRIVATE');""")

    def intercept(route):
        req = route.request
        if req.is_navigation_request() and req.url.split("#")[0] == entry:
            route.fulfill(path=ROOT / "index.html")
            return
        requests.append(req)
        # Не отправляем тестовые визиты в реальный счётчик.
        if len(requests) == 1:
            route.fulfill(status=204)
        else:
            route.abort()

    context.route("**/*", intercept)
    panel = page.locator(".privacy")
    allow = panel.locator('[data-choice="yes"]')
    deny = panel.locator('[data-choice="no"]')
    home = entry + "#tgWebAppData=PRIVATE"
    page.goto(home, referer="https://example.org/?token=PRIVATE")
    panel.locator("summary").click()
    check_width(page)
    assert not requests
    deny.click()
    page.reload()
    page.locator('[data-route="catalog"]').click()
    expect(page.locator(".grid .item")).to_have_count(10)
    page.locator("#back").click()
    expect(page.locator("h1")).to_have_text("Сортировка мусора")
    panel.locator("summary").click()
    assert not requests
    with page.expect_request(target + "*"):
        allow.click()
    expect(deny).to_have_text("Отозвать согласие")
    page.locator('[data-route="learn"]').click()
    page.locator('[data-go="learn/recycling"]').click()
    page.locator("#back").click()
    page.locator("#back").click()
    assert len(requests) == 1
    # Сохранённое согласие, отказ сети и открытие карточки.
    with page.expect_request(target + "*"):
        page.reload()
    page.locator('[data-route="catalog"]').click()
    page.locator('[data-open="bag"]').click()
    expect(page.locator(".verdict")).to_be_visible()
    page.locator("#back").click()
    page.locator("#back").click()
    panel.locator("summary").click()
    expect(deny).to_have_text("Отозвать согласие")
    deny.click()
    page.reload()
    expect(panel.locator("summary")).to_contain_text("выкл.")
    page.locator('[data-route="places"]').click()
    expect(page.locator(".places a")).to_have_count(4)
    assert len(requests) == 2, len(requests)
    for req in requests:
        headers = req.all_headers()
        assert req.method == "GET" and req.url == expected and req.post_data is None
        assert "referer" not in headers and "cookie" not in headers
        assert "PRIVATE" not in str(headers) and "12345678" not in str(headers)
    assert not errors, errors
    context.close()
    print(f"{width} px: согласие, отказ, отзыв, один запрос и блокировка сети — OK")


if __name__ == "__main__":
    assert hashlib.sha256((ROOT / "Index_V11.html").read_bytes()).hexdigest() == V11, "Изменён V11"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=which("google-chrome") or which("chromium"))
        for width in (320, 390):
            check_app(browser, width)
            check_privacy(browser, width)
        browser.close()

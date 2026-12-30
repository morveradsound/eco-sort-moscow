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


LEARN = (ROOT / "ITERATION_0.2.1_LEARN.md").read_text(encoding="utf-8")


def check_sources(page, *keys):
    sources = page.locator("details.references").filter(has=page.get_by_text("Источники", exact=True))
    expect(sources).to_have_count(1)
    expect(sources.locator(".sources a").first).not_to_be_visible()
    sources.locator("summary").click()
    expect(sources).to_contain_text("30.12.2026")
    links = [link.get_attribute("href") for link in sources.locator("a").all()]
    assert len(links) == len(set(links)) > 0
    assert all(url.startswith("https://") and url in LEARN for url in links)
    for key in keys:
        line = next(line for line in LEARN.splitlines() if line.startswith(f"| L-{key} |"))
        assert re.search(r"\((https://[^)]+)\)", line)[1] in links, (key, page.url)
    assert not re.search(r"L-[MRS]\d\d", page.locator("main").inner_text())
    check_width(page)
    sources.locator("summary").click()


def check_learning(page):
    def follow(path):
        page.locator(f'[data-go="learn/{path}"]').click()
        expect(page).to_have_url(re.compile(f"#/learn/{path}$"))
        check_width(page)

    def back(path):
        page.locator("#back").click()
        expect(page).to_have_url(re.compile(f"#/{path}$"))

    follow("recycling")
    streams = page.locator(".process .streams > div")
    expect(streams).to_have_count(2)
    for i, label in enumerate(["Синий бак", "Серый бак"]):
        expect(streams.nth(i)).to_contain_text(label)
        expect(streams.nth(i)).to_contain_text("Отдельный вывоз")
        expect(streams.nth(i)).to_contain_text("Сортировка")
    expect(page.locator(".outcome")).to_have_count(2)
    expect(page.locator(".process")).to_contain_text("Остаток")
    expect(page.locator(".process figcaption")).to_contain_text("Батарейки и технику сдают отдельно")
    expect(page.locator(".chain")).to_have_count(5)
    expect(page.locator(".question")).to_have_count(4)
    for summary in page.locator(".question summary").all():
        summary.click()
    expect(page.locator(".question[open]")).to_have_count(4)
    check_sources(page, "M01", "M03", "S05", "S10")
    follow("materials")
    page.go_back()
    expect(page.locator(".question[open]")).to_have_count(4)
    page.go_forward()
    expect(page.locator(".code")).to_have_count(7)
    check_sources(page, "M01", "R01", "S01")
    for i, code in enumerate(("pet01", "hdpe02", "pvc03", "ldpe04", "pp05", "ps06", "other07"), 1):
        follow("materials/" + code)
        expect(page.locator("h1")).to_contain_text(f"0{i} {code[:-2].upper()}")
        assert 2 <= page.locator(".lesson section").count() <= 3
        expect(page.locator(".takeaway")).to_be_visible()
        check_sources(page, "M01", "R01")
        if code in ("ldpe04", "ps06"):
            follow("complex/films" if code == "ldpe04" else "complex/foam")
            back("learn/materials/" + code)
        back("learn/materials")
        expect(page.locator(".code").nth(i-1)).to_be_in_viewport()
    expect(page.locator(".other")).to_have_count(3)
    for summary in page.locator(".other summary").all():
        summary.click()
    check_width(page)
    follow("wrap")
    page.locator("summary").click()
    page.locator("#practice").click()
    expect(page.locator(".verdict")).to_be_visible()
    back("learn/wrap")
    expect(page.locator(".references[open]")).to_be_visible()
    back("learn/materials")
    expect(page.locator(".other[open]")).to_have_count(3)
    follow("complex")
    expect(page.locator(".topics button")).to_have_count(4)
    check_sources(page, "M07", "S03")
    cases = [
        ("electronics", "Электроника и техника", "M11", "S04", "battery"),
        ("toothbrush", "Зубные щётки", "M06", "M07", "complex/electronics"),
        ("films", "Пакеты и плёнка", "M09", "S02", "materials/ldpe04"),
        ("foam", "Пенопласт и вспенённая упаковка", "M05", "S02", "materials/ps06"),
    ]
    for key, title, source, extra, related in cases:
        follow("complex/" + key)
        expect(page.locator("h1")).to_have_text(title)
        expect(page.locator(".takeaway")).to_be_visible()
        assert page.locator(".lesson section").count() >= 2
        check_sources(page, source, extra)
        if key != "foam":
            line = next(line for line in LEARN.splitlines() if line.startswith(f"| L-{source} |"))
            assert re.search(r"\((https://[^)]+)\)", line)[1] in [
                link.get_attribute("href") for link in page.locator(".place").all()]
        if key == "films":
            expect(page.locator('[data-topic="pet"],[data-go*="pet"]')).to_have_count(0)
        follow(related)
        back("learn/complex/" + key)
        back("learn/complex")
    back("learn/materials")
    back("learn/recycling")
    back("learn")
    for path in ("materials", "complex"):
        follow(path)
        back("learn")


def check_app(browser, width):
    page = browser.new_page(viewport={"width": width, "height": 760}, is_mobile=True, has_touch=True)
    page.set_default_timeout(5000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    # Даём странице обычный URL для History API без сетевого запроса.
    url = "https://app.test/index.html"
    unexpected = []

    def block_external(route):
        unexpected.append(route.request.url.split("?")[0])
        route.abort()

    # Только локальная копия приложения и явно имитированные переходы «Где сдать».
    page.context.route("**/*", block_external)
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
    check_learning(page)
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
    page.goto(url + "#/learn/pet01")
    expect(heading).to_have_text("01 PET / PETE")
    check_sources(page, "R01", "S06")
    page.locator("#back").click()
    expect(heading).to_have_text("Материалы и маркировка")
    page.goto(url + "#/item/pet")
    page.locator('[data-go="learn/pet01"]').click()
    expect(heading).to_have_text("01 PET / PETE")
    page.locator("#back").click()
    expect(page.locator(".verdict")).to_be_visible()
    assert not unexpected, unexpected
    assert not errors, errors
    page.close()
    print(f"{width} px: 10 карточек, 9 блоков устойчивости, 10 тем, 5 цепочек, 7 кодов, 4 сложные темы, 4 ссылки, «Скоро» и возврат — OK")


if __name__ == "__main__":
    assert hashlib.sha256((ROOT / "Index_V11.html").read_bytes()).hexdigest() == V11, "Изменён V11"
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    assert not re.search(r"metrika|mc\.yandex|116414632|data-choice|consentKey|<noscript|аналитик", html, re.I)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=which("google-chrome") or which("chromium"))
        for width in (320, 390, 430):
            check_app(browser, width)
        browser.close()

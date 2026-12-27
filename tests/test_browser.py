"""The web page in a real browser: the work of an archivist from start to end."""
import socket
import threading
import time

import pytest
import uvicorn

from archive_explorer.api import create_app
from archive_explorer.archive import Archive
from scripts.corpus import read

from .conftest import LETTER, MINUTES, WEDDING

playwright = pytest.importorskip("playwright.sync_api")
pytestmark = pytest.mark.browser

ATTACK = """Trapani, 3 maggio 1920

Caro <img src=x onerror="window.hacked=1"> Pietro,
<script>window.hacked=1</script> saluti dal signor <b onmouseover=alert(1)>Bellini</b>.

Rosa <svg/onload=window.hacked=1> Marchetti"""


@pytest.fixture(scope="module")
def browser():
    with playwright.sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except playwright.Error:
            pytest.skip("no browser: run 'playwright install chromium'")
        yield browser
        browser.close()


@pytest.fixture
def site(tmp_path):
    """The program running on a free port, with three texts and one scan (number 4)."""
    path = tmp_path / "browser.db"
    archive = Archive(path)
    for name, text in (("letter.txt", LETTER), ("wedding.txt", WEDDING), ("minutes.txt", MINUTES)):
        archive.add(name, text.encode())
    scan = read("dev")[2].image
    archive.add(scan.name, scan.read_bytes())
    archive.close()
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(path), host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}/"
    server.should_exit = True
    thread.join()


@pytest.fixture
def page(browser, site):
    """A page that makes the test fail if there is any error in the browser."""
    context = browser.new_context(locale="en-US", viewport={"width": 1360, "height": 850}, base_url=site)
    page = context.new_page()
    page.set_default_timeout(8000)
    problems = []
    page.on("pageerror", lambda error: problems.append(str(error)))
    page.on("console", lambda m: problems.append(m.text) if m.type == "error" and "status of 4" not in m.text else None)
    page.on("dialog", lambda dialog: problems.append(f"dialog: {dialog.message}"))
    yield page
    context.close()
    assert problems == []


def open_document(page, number):
    page.goto(f"/#documents/{number}")
    page.wait_for_selector("#text mark")


def test_accepting_and_rejecting_names_with_the_keyboard(page):
    open_document(page, 1)
    page.locator("#text mark").first.focus()
    page.keyboard.press("Enter")                      # Tunisi
    page.keyboard.press("a")
    page.wait_for_selector("#text mark.LOC.accepted")
    assert page.evaluate("document.activeElement.textContent") == "12 marzo 1912"  # goes on to the next one
    page.keyboard.press("ArrowRight")
    assert page.evaluate("document.activeElement.textContent") == "Antonio Ferrara"
    page.keyboard.press("r")
    page.get_by_text("“Antonio Ferrara” rejected").wait_for()
    page.reload()
    page.wait_for_selector("#text mark.LOC.accepted")
    assert "Antonio Ferrara" not in page.locator("#text mark").all_text_contents()
    page.get_by_title("Restore this suggestion").click()
    page.locator("#text mark", has_text="Antonio Ferrara").wait_for()


def test_an_ambiguous_name_is_solved_with_one_click(page):
    page.goto("/#names")
    page.locator("tr", has_text="Carlo Bellini").wait_for()
    open_document(page, 1)
    page.fill("#missed", "stanza")                    # a second Bellini, added by hand
    page.get_by_role("button", name="Add", exact=True).click()
    page.locator("#strip").get_by_role("button", name="Change").click()
    page.fill("#name-value", "Teresa Bellini")
    page.locator("#strip").get_by_role("button", name="Save").click()
    page.get_by_text("“Teresa Bellini” accepted").wait_for()
    open_document(page, 3)
    page.locator("#text mark.doubtful", has_text="Bellini").click()
    page.locator("#strip").get_by_role("button", name="Carlo Bellini").click()
    page.locator("#text mark.accepted", has_text="Bellini").wait_for()


def test_search_marks_the_words_and_explains(page):
    page.goto("/")
    page.fill("#q", "matrimonio")
    result = page.locator("#results li", has_text="“sposo” is similar to “matrimonio”").first
    result.locator("b", has_text="sposo").wait_for()
    result.locator("a").click()
    page.locator("h1", has_text="Lettera di Rosa Marchetti a Pietro Marchetti, 1924").wait_for()
    page.get_by_text("Exact words only").click()
    page.get_by_text("Nothing found").wait_for()


def test_filters_and_timeline(page):
    page.goto("/")
    page.locator("#results li").nth(3).wait_for()
    page.locator("#timeline button:not([disabled])").first.click()
    page.locator("#count", has_text="1 document").wait_for()
    page.get_by_role("button", name="Remove the filter").click()
    page.locator("#count", has_text="4 documents").wait_for()
    page.get_by_text("Filter and sort").click()
    page.select_option("#kind", "verbale")
    page.locator("#count", has_text="1 document").wait_for()


def test_scan_and_text_point_to_each_other(page):
    open_document(page, 4)
    page.locator("#text mark", has_text="Palermo").click()
    box = page.locator("#scan .box").bounding_box()
    image = page.locator("#scan img").bounding_box()
    assert image["x"] < box["x"] < image["x"] + image["width"] and box["width"] > 10
    page.locator("#text mark", has_text="Lucia Conti").click()
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)  # the word on the scan
    assert page.locator("#text mark.chosen").text_content() == "Palermo"
    page.get_by_role("button", name="Larger").click()
    assert page.locator("#scan .sheet").bounding_box()["width"] > image["width"] * 1.4


def test_correcting_the_text_keeps_decisions_and_can_be_undone(page):
    open_document(page, 4)
    page.locator("#text mark", has_text="Palermo").click()
    page.locator("#strip").get_by_role("button", name="Accept").click()
    page.locator("#text mark.accepted", has_text="Palermo").wait_for()
    page.get_by_role("button", name="Correct the text").click()
    text = page.input_value("#new-text")
    page.fill("#new-text", text.replace("quaranta", "cinquanta"))
    page.get_by_role("button", name="Save the text").click()
    page.get_by_text("You have corrected this text.").wait_for()
    assert "cinquanta" in page.text_content("#text")
    assert page.locator("#text mark.accepted", has_text="Palermo").count() == 1
    page.get_by_role("button", name="Go back to the text read by the program").click()
    page.locator("#text", has_text="quaranta").wait_for()


def test_an_unsaved_correction_is_not_lost(page):
    open_document(page, 1)
    page.get_by_role("button", name="Correct the text").click()
    page.fill("#new-text", "Una correzione non salvata")
    page.evaluate("location.hash = 'documents/2'")
    page.locator("#text mark", has_text="Matteo Leone").wait_for()
    page.evaluate("location.hash = 'documents/1'")
    page.wait_for_selector("#new-text")
    assert page.input_value("#new-text") == "Una correzione non salvata"
    page.get_by_role("button", name="Cancel").click()
    page.locator("#text mark", has_text="Carlo Bellini").wait_for()


def test_marking_selected_text_as_a_name(page):
    open_document(page, 1)
    page.evaluate("""() => {
        const walker = document.createTreeWalker(document.getElementById("text"), NodeFilter.SHOW_TEXT);
        while (walker.nextNode()) {
            const at = walker.currentNode.data.indexOf("porto");
            if (at < 0) continue;
            getSelection().setBaseAndExtent(walker.currentNode, at, walker.currentNode, at + 5);
        }
        document.getElementById("text").dispatchEvent(new MouseEvent("mouseup", { bubbles: true }));
    }""")
    page.locator("#strip").get_by_role("button", name="Place").click()
    page.locator("#text mark.accepted", has_text="porto").wait_for()
    page.locator("#strip").get_by_role("button", name="Remove").click()
    page.get_by_text("“porto” rejected").wait_for()
    assert "porto" not in page.locator("#text mark").all_text_contents()


def test_description(page):
    open_document(page, 2)
    page.get_by_role("tab", name="Description").click()
    field = page.locator("form.field", has=page.locator("#field-date"))
    page.fill("#field-date", "10 agosto")
    field.get_by_role("button", name="Save").click()
    page.locator("#message.error", has_text="Write the date as").wait_for()
    page.fill("#field-date", "1924-08")
    field.get_by_role("button", name="Save").click()
    field.get_by_text("The program suggested: 1924-08-10").wait_for()
    page.fill("#field-extent", "1 foglio")  # not saved yet: saving another field must not lose it
    page.get_by_role("button", name="Confirm all suggestions").click()
    page.get_by_text("Still missing: Extent").wait_for()
    assert page.input_value("#field-extent") == "1 foglio"
    page.locator("form.field", has=page.locator("#field-extent")).get_by_role("button", name="Save").click()
    page.get_by_text("The six essential elements are confirmed").wait_for()
    page.get_by_role("tab", name="History").click()
    page.locator("td", has_text="extent: 1 foglio").wait_for()


def test_renaming_a_person_everywhere_and_undoing_it(page):
    page.goto("/#names")
    page.locator("tr", has_text="Rosa Marchetti").get_by_role("button", name="Rename or merge").click()
    page.fill("#target", "Rosa Marchetti in Leone")
    page.locator("dialog").get_by_role("button", name="Save").click()
    page.locator("th", has_text="Rosa Marchetti in Leone").wait_for()
    page.get_by_role("button", name="Undo: Rosa Marchetti").click()
    page.locator("#decisions h2").wait_for(state="detached")
    page.locator("tr", has_text="Pietro Marchetti").get_by_role("button", name="Show the 2 documents").click()
    page.locator("#count", has_text="2 documents").wait_for()


def test_network(page):
    page.goto("/#network")
    page.locator("g.node", has_text="Pietro Marchetti").focus()
    page.keyboard.press("Enter")
    page.locator("#about h2", has_text="Pietro Marchetti").wait_for()
    page.locator("#about li", has_text="Rosa Marchetti").wait_for()
    page.locator("#about").get_by_role("button", name="Show the 2 documents").click()
    page.locator("#count", has_text="2 documents").wait_for()


def test_adding_files_reviewing_and_deleting(page, tmp_path):
    (tmp_path / "new.txt").write_text("Genova, 2 maggio 1900\n\nCaro Luigi,\nciao.", encoding="utf-8")
    (tmp_path / "wrong.png").write_text("no image", encoding="utf-8")
    page.goto("/")
    page.set_input_files("#file", [tmp_path / "wrong.png", tmp_path / "new.txt"])
    page.locator("#message.error", has_text="wrong.png: The file is damaged").wait_for()
    page.locator("h1", has_text="Lettera a Luigi, 1900").wait_for()
    page.get_by_role("button", name="Mark as reviewed").click()
    page.locator("#progress", has_text="1 of 5 reviewed").wait_for()
    page.get_by_role("button", name="Delete").click()
    page.locator("dialog").get_by_role("button", name="Cancel").click()
    page.get_by_role("button", name="Delete").click()
    page.locator("dialog").get_by_role("button", name="Delete").click()
    page.locator("#count", has_text="4 documents").wait_for()


def test_documents_and_file_names_cannot_run_code(page, tmp_path):
    page.goto("/")
    page.set_input_files("#file", [{"name": "<img src=x onerror=window.hacked=1>.txt", "mimeType": "text/plain",
                                    "buffer": ATTACK.encode()}])
    page.wait_for_selector("#text")
    assert page.text_content("#text") == ATTACK
    page.fill("#q", "<img src=x onerror=window.hacked=1>")
    page.locator("#count", has_text="Best answers").wait_for()
    for view in ("names", "network", "fonds", "documents"):
        page.goto(f"/#{view}")
        page.wait_for_selector("h1, #results li")
    assert page.evaluate("window.hacked") is None
    assert page.locator("main img[src=x], main script").count() == 0


def test_moving_quickly_between_views_shows_the_last_one(page):
    for number in range(5):
        page.goto(f"/#documents/{number % 4 + 1}")
        page.evaluate("location.hash = 'network'; location.hash = 'documents/2'; location.hash = 'names'")
        page.locator("main table").wait_for()
        page.wait_for_timeout(100)
        assert page.locator("main h1").all_text_contents() == ["Names"]


@pytest.mark.parametrize("width", [390, 820, 1360])
def test_every_view_fits_and_is_translated(browser, site, width):
    context = browser.new_context(locale="it-IT", viewport={"width": width, "height": 844}, base_url=site)
    page = context.new_page()
    for view, ready in (("documents", "#results a"), ("documents/4", "#text mark"), ("names", "table"),
                        ("network", "g.node"), ("fonds", "form.field")):
        page.goto(f"/#{view}")
        page.wait_for_selector(ready)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), view
    page.goto("/#documents/4")
    for mark in page.locator("#text mark").all():
        mark.click()
    for name in ("Descrizione", "Cronologia"):
        page.get_by_role("tab", name=name).click()
        page.wait_for_selector("form.field, table.history")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), name
    assert page.evaluate("import('/static/i18n.js').then((i18n) => [...i18n.missing])") == []
    page.get_by_role("button", name="English").click()
    page.get_by_role("tab", name="History").wait_for()
    context.close()

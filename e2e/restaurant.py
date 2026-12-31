"""
A restaurant from its sign-up to a change in a week that was already published, in a real browser.

    python e2e/restaurant.py --url http://localhost:8021 --log server.log [--browser firefox] [--shots folder]

The server must be a throwaway one with MAIL_PROVIDER=log and ALLOW_SIGNUP=true: the links of the emails are read
from its log. It creates new companies each time, so it can be repeated on the same database.

With --claude 8099 it also goes through the chat of the guide, with e2e/claude.py in the place of Claude. That server
needs ANTHROPIC_BASE_URL=http://127.0.0.1:8099 and ANTHROPIC_API_KEY=anything.
"""
import csv
import argparse
import pathlib
import re
import time
from datetime import date, timedelta

from playwright.sync_api import expect, sync_playwright

from claude import MANAGEMENT, RULES, Claude, on, place

expect.set_options(timeout=15000)

PASSWORD = "un-turno-de-noche"
AREAS = {"Cocina": (1, 3, ["Cocinero", "Ayudante"]), "Salón": (1, 4, ["Camarero"]), "Barra": (1, 2, ["Bartender"])}
TEAM = [
    ("Lucía Fernández", "Cocinero"), ("Marco Rossi", "Cocinero"), ("Ines Weber", "Ayudante"), ("Diego Suárez", "Ayudante"), ("Paula Núñez", "Camarero"),
    ("Jonas Klein", "Camarero"), ("Sofía Ríos", "Camarero"), ("Tomás Vidal", "Bartender"), ("Emma Vogel", "Bartender"), ("Nadia Costa", "Bartender"),
]

EMOJIS = {
    "🥗": ["Ensaladas", "ENSALADA", "Salatbar", "Insalate", "Cocina fría"], "🍝": ["Pasta", "Pastaküche"], "🍕": ["Pizza", "Pizzería"],
    "🍸": ["Barra", "Bar", "Theke"], "🧽": ["Spüle", "Spuele", "SPÜLKÜCHE", "Lavaggio", "Dishwashing"], "🍳": ["Cocina", "Küche", "Kitchen", "Cucina"], "🍰": ["Kuchentheke", "Postres"],
    "🍽️": ["Zona Ñandú", "Embarque", "Panel", "123", ""],
}

# (what they are paid, their shifts as [day, from, to] in hours, the cost of each one, what is left without a shift). The week starts on 2027-01-04.
FRIDAY, HOURLY, SALARY = [4, 18, 26], {"pay_type": "hourly", "hourly_wage": 10, "monthly_hours": 160}, {"pay_type": "salary", "monthly_salary": 2600, "monthly_hours": 160}
ALL_DAY = {"on_date": None, "start_time": None, "end_time": None}
PAY = [
    (HOURLY, [], [[0, 10, 18]], [80], 0),
    # A shift that crosses midnight only gets the hours of that day; the amount per shift is of the day on which it starts
    (HOURLY, [{**ALL_DAY, "kind": "per_hour", "amount": 2, "week_days": [4]}], [FRIDAY], [92], 0),
    (HOURLY, [{**ALL_DAY, "kind": "percent", "amount": 50, "week_days": [5]}], [FRIDAY], [90], 0),
    (HOURLY, [{**ALL_DAY, "kind": "per_shift", "amount": 30, "week_days": [4]}], [FRIDAY], [110], 0),
    (HOURLY, [{**ALL_DAY, "kind": "per_shift", "amount": 30, "week_days": [5]}], [FRIDAY], [80], 0),
    (HOURLY, [{"kind": "per_hour", "amount": 3, "week_days": [4], "on_date": None, "start_time": "22:00:00", "end_time": "02:00:00"}], [FRIDAY], [92], 0),
    (HOURLY, [{**ALL_DAY, "kind": "per_hour", "amount": 1, "week_days": None, "on_date": "2027-01-09"}], [FRIDAY], [82], 0),
    # The night of the last day goes on into the Monday that comes after
    (HOURLY, [{**ALL_DAY, "kind": "per_hour", "amount": 1, "week_days": [0]}], [[6, 18, 26]], [82], 0),
    # Several are added up, and percentages are always of the base
    (HOURLY, [{**ALL_DAY, "kind": "percent", "amount": 10, "week_days": [0]}, {**ALL_DAY, "kind": "percent", "amount": 10, "week_days": [0]}, {**ALL_DAY, "kind": "per_hour", "amount": 1, "week_days": [0]}], [[0, 10, 20]], [130], 0),
    # A salary costs the same with any hours
    (SALARY, [], [[0, 10, 18], [1, 10, 14]], [400, 200], 0),
    (SALARY, [], [[day, 10, 20] for day in range(6)], [100] * 6, 0),
    (SALARY, [{**ALL_DAY, "kind": "percent", "amount": 100, "week_days": [0]}], [[0, 10, 18]], [730], 0),
    (SALARY, [], [], [], 600),
]


RULES_SAVED = "Cambios guardados."


class Restaurant:
    def __init__(self, browser, options):
        self.browser, self.url, self.log = browser, options.url.rstrip("/"), pathlib.Path(options.log)
        self.shots = pathlib.Path(options.shots) if options.shots else None
        self.stamp = f"{int(time.time()):x}"
        self.monday = date.today() + timedelta(days=7 - date.today().weekday())
        self.faults, self.steps = [], []
        self.claude = Claude(options.claude) if options.claude else None

    def page(self, who, **context):
        page = self.browser.new_context(**{"viewport": {"width": 1440, "height": 900}, "locale": "es-AR", **context}).new_page()
        page.on("pageerror", lambda fault: self.faults.append(f"{who}: {fault}"))
        # A refused request is also written in the console; here only what the page itself does wrong matters.
        page.on("console", lambda line: self.faults.append(f"{who}: {line.text}") if line.type == "error" and "Failed to load resource" not in line.text and "status of" not in line.text else None)
        page.set_default_timeout(15000)
        return page

    def done(self, text, page=None):
        self.steps.append(text)
        print(f"{len(self.steps):>2}. {text}", flush=True)
        if self.shots and page:
            page.wait_for_timeout(300)
            before = len(self.faults)
            page.screenshot(path=str(self.shots / f"{len(self.steps):02}.png"), full_page=True)
            page.wait_for_timeout(50)
            del self.faults[before:]  # to take it, WebKit adds a style that the page rightly refuses

    def link(self, path, email):
        """The last one that the server would have sent to that address."""
        for _ in range(100):
            for message in reversed(self.log.read_text(encoding="utf-8", errors="replace").split("Email that was not sent")):
                found = f"To: {email}\n" in message and re.search(rf"\S+/#/{path}\?token=\S+", message)
                if found:
                    return found.group(0)
            time.sleep(0.2)
        raise AssertionError(f"No email with a link for {path}")

    def mails(self, email):
        return self.log.read_text(encoding="utf-8", errors="replace").count(f"To: {email}\n")

    def api(self, page, method, path, body=None, status=None):
        response = page.request.fetch(self.url + path, method=method, data=body, headers={"X-Requested-With": "GastroScheduler", "Origin": self.url})
        assert response.status == status if status else response.ok, (method, path, response.status, response.text()[:300])
        return response.json() if response.text() else None

    def go(self, page, address):
        page.goto(f"{self.url}/#{address}")

    def sign_up(self, page, company, email):
        self.go(page, "/crear-cuenta")
        page.get_by_label("Nombre de la empresa").fill(company)
        page.get_by_label("Correo", exact=True).fill(email)
        page.get_by_label("Contraseña", exact=True).fill(PASSWORD)
        page.get_by_role("button", name="Crear cuenta").click()
        expect(page.get_by_role("heading", name="Revisá tu correo")).to_be_visible()
        page.goto(self.link("verificar", email))
        page.get_by_label("Tu contraseña").fill(PASSWORD)
        page.get_by_role("button", name="Verificar", exact=True).click()
        expect(page.get_by_role("heading", name="Correo verificado")).to_be_visible()
        page.get_by_role("link", name="Entrar").click()
        self.sign_in(page, email)

    def questions(self, page):
        """The guide starts with the chat only if the server has an assistant."""
        if self.claude:
            page.get_by_role("button", name="Prefiero responder preguntas").click()
        expect(page.get_by_role("heading", name="¿Qué días abrís y a qué hora?", level=2)).to_be_visible()

    def emojis(self, page):
        """They come from the name. The one chosen by hand stays when the name changes, and two that are equal get a number."""
        card = lambda name: page.locator(".dept", has=page.get_by_role("heading", name=name, exact=True))
        found = page.evaluate("""async (names) => {
            const { emojiFor } = await import([...document.querySelectorAll("link[rel=modulepreload]")].map((item) => item.getAttribute("href")).find((path) => path.endsWith("area-style.js")));
            return names.map(emojiFor);
        }""", [name for names in EMOJIS.values() for name in names])
        assert found == [emoji for emoji, names in EMOJIS.items() for name in names], found
        expect(card("Barra").locator(".dept-mark")).to_have_text("🍸")
        for name, change in (("Barra", "Pizza"), ("Barra", None)):
            page.get_by_role("button", name=f"Acciones de {name}").click()
            page.get_by_role("menuitem", name="Editar área").click()
            box = page.locator("dialog")
            box.get_by_text("Cambiar", exact=True).click()
            box.get_by_role("radio", name=change or "Automático", exact=True).check(force=True)
            box.get_by_label("Nombre").fill("Tragos" if change else "Barra")
            box.get_by_role("button", name="Guardar").click()
            expect(card("Tragos" if change else "Barra").locator(".dept-mark")).to_have_text("🍕" if change else "🍸")
            if change:
                page.get_by_role("button", name="Acciones de Tragos").click()
                page.get_by_role("menuitem", name="Editar área").click()
                box.get_by_label("Nombre").fill("Barra")
                box.get_by_role("button", name="Guardar").click()
                expect(card("Barra").locator(".dept-mark")).to_have_text("🍕")

    def pay(self, page, branch, people):
        """The cost is worked out in one place and every screen shows the same. The team never sees it."""
        found = page.evaluate("""async (cases) => {
            const path = [...document.querySelectorAll("link[rel=modulepreload]")].map((item) => item.getAttribute("href")).find((href) => href.endsWith("/pay.js"));
            const { costsOf } = await import(path);
            return cases.map(([pay, bonuses, shifts]) => {
                const people = new Map([[1, { id: 1, is_active: true, ...pay, bonuses }], [2, { id: 2, is_active: true, pay_type: "hourly", hourly_wage: null, bonuses: [] }]]);
                const placed = [...shifts, [0, 1, 2]].map(([day, from, to], i) => ({ day, start: (day * 24 + from) * 60, end: (day * 24 + to) * 60, shift: { id: i, employee_id: i < shifts.length ? 1 : 2 } }));
                const { items, unassigned } = costsOf("2027-01-04", placed, people);
                return [shifts.map((_, i) => items.get(i).base + items.get(i).bonus), unassigned.get(1) ?? 0];
            });
        }""", PAY)
        for (*_, costs, rest), (shown, left) in zip(PAY, found):
            assert [round(cost, 6) for cost in shown] == costs and round(left, 6) == rest, (costs, rest, shown, left)

        self.go(page, f"/equipo/persona?id={people['Lucía Fernández']}")
        page.get_by_role("button", name="Editar", exact=True).click()
        page.locator("dialog").get_by_label("Sueldo fijo mensual").check()
        expect(page.locator("dialog").get_by_label(re.compile("Valor hora"))).to_be_hidden()
        page.locator("dialog").get_by_label(re.compile("Sueldo mensual bruto")).fill("2.600")
        expect(page.locator("dialog").get_by_text(re.compile(r"Son €\s*600 por semana"))).to_be_visible()
        page.locator("dialog").get_by_role("button", name="Guardar").click()
        expect(page.get_by_text("€ 2.600 por mes")).to_be_visible()
        page.get_by_role("button", name="Cambiar los bonos").click()
        page.locator("dialog").get_by_role("button", name="Agregar bono").click()
        page.locator("dialog").get_by_role("button", name="Guardar").click()
        expect(page.locator("dialog").get_by_text("Marcá al menos un día.")).to_be_visible()
        for day in ("sábado", "domingo"):
            page.locator("dialog").get_by_label(day, exact=True).check(force=True)
        page.locator("dialog").get_by_label("Cuánto").fill("25")
        page.locator("dialog").get_by_label("Cómo se calcula").select_option("percent")
        expect(page.locator("dialog").get_by_text("Los sábados y domingos: 25 % más por hora (€ 4,06).")).to_be_visible()
        page.locator("dialog").get_by_role("button", name="Guardar").click()
        expect(page.get_by_text("Bonos de Lucía Fernández guardados.")).to_be_visible()

        # Somebody with a salary and without shifts
        self.api(page, "POST", "/employee/", {"name": "Greta Lang", "monthly_hours": 80, "pay_type": "salary", "monthly_salary": 1300, "branch_id": branch})
        page.reload()  # she was not added from the page, which keeps what it has just read for a few seconds
        totals = {}
        for name, address, card in (("panel", f"/panel?semana={self.monday}", ".card"), ("analysis", f"/analisis?semana={self.monday}&ver=costo", ".metric"), ("planner", f"/planificador?semana={self.monday}", ".metric")):
            self.go(page, address)
            totals[name] = page.locator(card, has_text="Costo laboral").locator(".metric-value").first.inner_text()
        self.go(page, f"/semana?semana={self.monday}")
        text = page.locator("div", has_text=re.compile(r"^€\s*[\d.]+\s*en sueldos")).last.inner_text()
        totals["shifts"] = re.match(r"€\s*[\d.]+", text).group(0)
        assert "(€ 300 de quienes no tienen turnos)" in text.replace("\xa0", " "), text
        page.get_by_role("button", name="Compartir").click()
        with page.expect_download() as download:
            page.get_by_role("menuitem", name="Descargar la semana").click()
        rows = list(csv.reader(pathlib.Path(download.value.path()).read_text(encoding="utf-8-sig").splitlines(), delimiter=";"))
        total = sum(float(row[rows[0].index("Costo")].replace(",", ".") or 0) for row in rows[1:])
        assert {int(re.sub(r"\D", "", text)) for text in totals.values()} == {int(total + 0.5)}, (totals, total)  # the screen rounds the halves up

    def hours(self, page, branch):
        """The week as bars: dragged, with the keyboard, written, several days at once, copied and closed."""
        said = lambda day: page.locator(".hours-days .hours-row").nth(day).locator("button.hours-text")
        end = lambda text: page.get_by_role("slider", name=text)
        def drag(handle, hours, by):
            box, hour = handle.bounding_box(), page.locator(".hours-track").first.bounding_box()["width"] / 24
            x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
            page.mouse.move(x, y)
            page.mouse.down()
            page.mouse.move(x + hours * hour, y, steps=4)
            by()
        page.get_by_role("button", name="Poner horario al lunes").click()
        expect(said(0)).to_have_text("11:00 a 23:00, 12 h")
        drag(end("Lunes: cierre"), 3, page.mouse.up)
        expect(said(0)).to_have_text("11:00 a 02:00 del martes, 15 h")
        drag(end("Lunes: apertura"), 5, lambda: page.keyboard.press("Escape"))
        page.mouse.up()
        expect(said(0)).to_have_text("11:00 a 02:00 del martes, 15 h")
        end("Lunes: apertura").press("ArrowLeft")
        end("Lunes: apertura").press("PageUp")
        expect(said(0)).to_have_text("11:45 a 02:00 del martes, 14 h 15 min")

        page.get_by_role("button", name="Copiar el horario del lunes a otros días").click()
        page.locator("dialog").get_by_label("Domingo").check()
        page.locator("dialog").get_by_role("button", name="Copiar", exact=True).click()
        expect(said(6)).to_have_text("11:45 a 02:00 del lunes, 14 h 15 min")
        page.get_by_role("switch", name="Domingo: abierto").click()
        page.get_by_role("button", name="Martes", exact=True).click()
        page.get_by_role("button", name="Jueves", exact=True).click()
        page.get_by_role("group", name="Días elegidos").get_by_role("button", name="Con horario").click()
        page.get_by_label("Abre", exact=True).fill("18:00")
        page.get_by_label("Cierra", exact=True).fill("18:00")
        expect(page.get_by_text("Apertura y cierre no pueden ser iguales.")).to_be_visible()
        page.get_by_label("Cierra", exact=True).fill("01:20")
        expect(said(1)).to_have_text("18:00 a 01:20 del miércoles, 7 h 20 min")
        page.get_by_role("button", name="Guardar horario").click()
        expect(page.get_by_text("Horario guardado.")).to_be_visible()
        saved = [(day["is_closed"], day["opening"][:5], day["closing"][:5]) for day in self.api(page, "GET", f"/branch/{branch}/settings/")]
        free, late = (False, "00:00", "00:00"), (False, "18:00", "01:20")
        assert saved[:6] == [(False, "11:45", "02:00"), late, free, late, free, free] and saved[6][0], saved

        # The restaurant of the rest of the story: every day from 10 to 22
        page.get_by_role("button", name="Elegir todos").click()
        page.get_by_role("group", name="Días elegidos").get_by_role("button", name="Con horario").click()
        page.get_by_label("Abre", exact=True).fill("10:00")
        page.get_by_label("Cierra", exact=True).fill("22:00")
        expect(page.get_by_text("Hay cambios sin guardar.")).to_be_visible()
        page.get_by_role("button", name="Guardar horario").click()
        expect(page.get_by_text("Hay cambios sin guardar.")).to_have_count(0)
        assert {(day["is_closed"], day["opening"], day["closing"]) for day in self.api(page, "GET", f"/branch/{branch}/settings/")} == {(False, "10:00:00", "22:00:00")}

    def demand(self, page, branch):
        """The level of a day proposes, what is written by hand is what counts, and the rest of the week stays as it was."""
        broken = page.evaluate("""async () => {
            const path = [...document.querySelectorAll("link[rel=modulepreload]")].map((item) => item.getAttribute("href")).find((href) => href.endsWith("/js/demand.js"));
            const { peaksFrom, staffOf } = await import(path);
            const cases = [new Array(336).fill(1), new Array(336).fill(4), Array.from({ length: 336 }, (_, i) => (i < 60 || i > 330 ? 3 : 1))];
            for (let n = 0; n < 200; n++) { const long = 1 + (n % 70); let count = 1; cases.push(Array.from({ length: 336 }, (_, i) => { if (i % long === 0) count = Math.floor(Math.random() * 4); return count; })); }
            return cases.filter((staff) => { const peaks = peaksFrom(staff, 1); return peaks.some((peak) => peak.start_time === peak.end_time) || staffOf({ minimum_staff: 1, peaks }).join() !== staff.join(); }).length;
        }""")
        assert broken == 0, "What is written as peaks reads the same"

        before = {area["name"]: area for area in self.api(page, "GET", f"/branch/{branch}/areas")}
        self.go(page, "/planificador")
        page.get_by_role("link", name="Cuánta gente hace falta por hora").click()
        cell = lambda area, hours: page.get_by_label(f"{area}, {hours}", exact=True)
        page.get_by_label("Cómo es el viernes").select_option("Intenso")
        expect(page.get_by_text("Viernes: propuesta para un día intenso.")).to_be_visible()
        expect(page.get_by_role("heading", name="Viernes")).to_be_visible()
        shown = [int(cell("Cocina", f"{hour}:00 a {hour + 1}:00").input_value()) for hour in range(10, 22)]
        assert max(shown) == 3 and all(abs(a - b) <= 1 for a, b in zip(shown, shown[1:])) and shown[0] == shown[-1] == 1, shown
        page.get_by_role("button", name="Deshacer").last.click()
        expect(cell("Salón", "19:00 a 20:00")).to_have_value("2")
        expect(cell("Cocina", "20:00 a 21:00")).to_have_value("1")
        page.get_by_label("Cómo es el viernes").select_option("Intenso")
        expect(cell("Cocina", "19:00 a 20:00")).to_have_value("3")
        bar = cell("Barra", "13:00 a 14:00")
        bar.fill("x")
        page.get_by_role("button", name="Guardar").click()
        expect(page.get_by_text("Hay 1 número que no se entiende")).to_be_visible()
        bar.fill("1")
        bar.press("ArrowUp")
        bar.press("ArrowUp")
        expect(bar).to_have_value("3")
        page.get_by_role("button", name="Guardar").click()
        expect(page.get_by_text(re.compile("Subió el máximo de Barra a 3"))).to_be_visible()
        after = {area["name"]: area for area in self.api(page, "GET", f"/branch/{branch}/areas")}
        saturday = lambda area: [peak for peak in area["peaks"] if peak["week_day"] == 5]
        assert saturday(after["Salón"]) == saturday(before["Salón"]) and saturday(after["Salón"]), "The other days stay"
        assert not [peak for peak in after["Cocina"]["peaks"] if peak["week_day"] != 4]
        assert {"week_day": 4, "start_time": "13:00:00", "end_time": "14:00:00", "minimum_staff": 3} in after["Barra"]["peaks"], after["Barra"]
        assert [day["level"] for day in self.api(page, "GET", f"/branch/{branch}/settings/")] == [None, None, None, None, 3, None, None]
        page.reload()
        expect(page.get_by_label("Cómo es el viernes")).to_have_value("3")
        # Such a Friday needs more people than this team has
        self.api(page, "PUT", f"/branch/{branch}/demand", {"areas": [{"area_id": area["id"], "minimum_staff": area["minimum_staff"], "peaks": area["peaks"]} for area in before.values()]})

    def preferences(self, page, branch, people):
        """A job of management in an area of its own, and what somebody prefers: the role that a new shift comes with."""
        kitchen = next(area["id"] for area in self.api(page, "GET", f"/branch/{branch}/areas") if area["name"] == "Cocina")
        self.go(page, f"/areas/detalle?id={kitchen}")
        page.get_by_role("button", name="Agregar puesto en Cocina").click()
        box = page.locator("dialog")
        box.get_by_label("Nombre del puesto").fill("Encargada de turno")
        expect(box.get_by_label("Nombre del área nueva")).to_be_hidden()
        box.get_by_label(re.compile("Es un puesto de management")).check()
        expect(box.get_by_label("Nombre del área nueva")).to_have_value("Management")
        box.get_by_role("button", name="Agregar puesto").click()
        expect(page.get_by_text("Encargada de turno agregado en Management.")).to_be_visible()

        def prefer(change):
            self.go(page, f"/equipo/persona?id={people['Ines Weber']}")
            page.get_by_role("button", name="Editar", exact=True).click()
            change()
            box.get_by_role("button", name="Guardar").click()
            expect(page.get_by_text("Datos de Ines Weber guardados.").last).to_be_visible()

        def new_shift(role):
            self.go(page, f"/equipo/persona?id={people['Ines Weber']}&ver=turnos")
            page.get_by_role("button", name="Agregar turno").last.click()
            assert box.get_by_label("Puesto", exact=True).evaluate("(select) => select.selectedOptions[0].textContent").startswith(role)
            page.keyboard.press("Escape")
            expect(box).to_have_count(0)

        def leads():
            box.get_by_label("Encargada de turno").check()
            box.get_by_role("checkbox", name="Cocinero").check()
            box.get_by_text("Preferencias (opcional)").click()
            expect(box.get_by_label(re.compile("Preferentemente management"))).to_be_checked()
            box.get_by_label("viernes", exact=True).check(force=True)
            box.get_by_label("A la noche", exact=True).check()

        def cooks():
            box.get_by_label(re.compile("Sin preferencia")).check()
            box.get_by_label("Puesto preferido").select_option(label="Cocinero")

        prefer(leads)
        expect(page.get_by_text("Prefiere trabajar viernes, a la noche")).to_be_visible()
        new_shift("Encargada de turno")
        prefer(cooks)
        expect(page.get_by_text("Prefiere Cocinero")).to_be_visible()
        new_shift("Cocinero")
        # Without that role there is nothing to prefer
        prefer(lambda: box.get_by_role("checkbox", name="Cocinero").uncheck())
        expect(page.get_by_text("Prefiere Cocinero")).to_have_count(0)
        person = next(item for item in self.api(page, "GET", f"/branch/{branch}/base?since={self.monday}")["employees"] if item["name"] == "Ines Weber")
        assert (person["preferred_role_id"], person["preferred_days"], person["preferred_band"], person["management_mode"], len(person["role_ids"])) == (None, [4], "evening", "any", 2), person

    def swap(self, page, branch, people):
        """Two people of different areas exchange their shifts: with the mouse and a role for each one, undone, and from the menu."""
        monday = self.monday + timedelta(days=70)
        team = lambda: {item["id"]: item for item in self.api(page, "GET", f"/branch/{branch}/base?since={monday}")["employees"]}
        ids = [people["Lucía Fernández"], people["Jonas Klein"]]
        own = [team()[person]["role_ids"][0] for person in ids]
        shifts = [self.api(page, "POST", "/shift/", {"employee_id": person, "role_id": role, "date": str(day), "start_date_time": f"{day}T{start}:00", "end_date_time": f"{day}T{end}:00"})["id"]
                  for person, role, day, start, end in ((ids[0], own[0], monday, "11:00", "17:00"), (ids[1], own[1], monday + timedelta(days=2), "15:00", "21:00"))]
        state = lambda: [{key: value for key, value in self.api(page, "GET", f"/shift/{shift}").items() if key != "version"} for shift in shifts]
        before, box = state(), page.locator("dialog")
        different = own[0] != own[1]

        self.go(page, f"/semana?semana={monday}")
        page.locator(f"[data-drag='{shifts[0]}']").drag_to(page.locator(f"[data-drag='{shifts[1]}']"))
        expect(box.get_by_role("heading", name="¿Intercambiar estos turnos?")).to_be_visible()
        assert state() == before, "Nothing changes before it is confirmed"
        if different:
            expect(box.get_by_text("Si se lo agregás le queda para siempre").first).to_be_visible()
        box.locator("button[type=submit]").click()
        expect(page.get_by_text("Lucía y Jonas intercambiaron sus turnos.")).to_be_visible()
        assert [item["employee_id"] for item in state()] == ids[::-1]
        page.get_by_role("button", name="Deshacer").last.click()
        expect(page.get_by_text("Listo, quedó como estaba.")).to_be_visible()
        assert state() == before
        assert [team()[person]["role_ids"][0] for person in ids] == own and (not different or own[1] not in team()[ids[0]]["role_ids"])

        # Whoever has that day blocked cannot take it, and it is said before asking the server
        self.api(page, "POST", "/lock/", {"employee_id": ids[0], "locked_date": str(monday + timedelta(days=2)), "lock_reason": "vacation"})
        page.reload()
        page.locator(f"[data-drag='{shifts[0]}']").press("Shift+F10") if self.browser.browser_type.name == "chromium" else page.locator(f"[data-drag='{shifts[0]}']").click(button="right")
        page.get_by_role("menuitem", name=re.compile("^Intercambiar con")).click()
        box.get_by_label("Por el turno de").select_option(str(shifts[1]))
        expect(box.get_by_text("Lucía Fernández tiene bloqueado el miércoles: vacaciones.")).to_be_visible()
        expect(box.locator("button[type=submit]")).to_have_count(0)
        page.keyboard.press("Escape")
        expect(box).to_have_count(0)

    def absences(self, page, branch, people):
        """A rectangle of days and people, dragging and with the keyboard: what is there is said before, and undoing puts it back."""
        monday = self.monday + timedelta(days=70)  # the week of the shifts that were swapped
        month = f"{monday:%Y-%m}"
        days = [monday + timedelta(days=number) for number in range(3)]
        if days[-1].month != monday.month:  # a rectangle of the calendar stays inside its month
            days = [monday - timedelta(days=number) for number in (2, 1, 0)]
        state = lambda: sorted((lock["employee_id"], lock["locked_date"], lock["lock_reason"], lock["note"]) for lock in self.api(page, "GET", f"/branch/{branch}/locks?from={month}-01&to={days[-1] + timedelta(days=20)}&limit=500") or [])
        cell = lambda person, day: page.locator(f"[data-focus-key='d-{person}-{day}']")
        self.api(page, "POST", "/lock/", {"employee_id": people["Lucía Fernández"], "locked_date": str(days[0]), "lock_reason": "wish", "note": "Mudanza"})
        before, box = state(), page.locator("dialog")
        self.go(page, "/panel")
        page.reload()
        self.go(page, f"/disponibilidad?mes={month}")
        expect(cell(people["Lucía Fernández"], days[0])).to_be_visible()
        names = page.locator(".avail tbody th a").all_inner_texts()
        row = names.index("Lucía Fernández")
        other = people[names[row + 1] if row + 1 < len(names) else names[row - 1]]
        cell(people["Lucía Fernández"], days[0]).drag_to(cell(other, days[-1]))
        expect(page.locator(".menu-note")).to_have_text("6 días, 2 personas")
        expect(page.locator(".avail .is-picked")).to_have_count(6)
        page.keyboard.press("Escape")
        expect(page.locator(".avail .is-picked")).to_have_count(0)
        assert state() == before, "Escape leaves everything as it was"

        cell(people["Lucía Fernández"], days[0]).drag_to(cell(other, days[-1]))
        page.get_by_role("menuitem", name="Enfermedad").click()
        expect(box.get_by_text("Ya hay ausencias cargadas")).to_be_visible()
        expect(box.get_by_text("Los turnos no se borran.")).to_be_visible()
        assert state() == before, "It asks before changing an absence"
        box.get_by_label("Cambiarla por enfermedad").check()
        box.locator("button[type=submit]").click()
        expect(page.get_by_text("Enfermedad: 6 días, 2 personas.")).to_be_visible()
        assert len([item for item in state() if item[2] == "sick"]) == 6
        page.get_by_role("button", name="Deshacer").last.click()
        expect(page.get_by_text("Listo, quedó como estaba.")).to_be_visible()
        assert state() == before, "Undoing also puts back the note"

        cell(other, days[0]).focus()
        page.keyboard.press("Shift+ArrowRight")
        page.keyboard.press("Enter")
        page.get_by_role("menuitem", name="Franco pedido").click()
        expect(page.get_by_text(re.compile("^Franco pedido: 2 días de "))).to_be_visible()
        assert len(state()) == len(before) + 2

    def sign_in(self, page, login, password=PASSWORD):
        page.get_by_label("Correo o usuario").fill(login)
        page.get_by_label("Contraseña", exact=True).fill(password)
        page.get_by_role("button", name="Entrar", exact=True).click()

    def run(self):
        owner = self.page("owner")
        email = f"duena-{self.stamp}@example.com"
        self.sign_up(owner, "La Esquina", email)
        expect(owner.get_by_role("heading", name="Preparemos La Esquina")).to_be_visible()
        self.done("A company registers and verifies its email", owner)

        owner.get_by_label("¿Dónde queda?").fill("Schwetzinger Str. 10, Mannheim")
        owner.get_by_role("button", name="Empezar").click()
        self.questions(owner)
        # This one is set up by hand; the guide is walked through with another company
        owner.get_by_role("button", name="Saltear la guía").click()
        expect(owner.get_by_role("heading", name="Antes de generar la semana")).to_be_visible()
        self.go(owner, "/ajustes?seccion=horarios")
        expect(owner.get_by_role("heading", name="Horario semanal")).to_be_visible()
        branch = self.api(owner, "GET", "/branch/")[0]["id"]
        self.hours(owner, branch)
        self.done("The owner creates a branch and its hours", owner)

        self.go(owner, "/areas")
        roles = {}
        for name, (low, high, jobs) in AREAS.items():
            owner.get_by_role("button", name="Agregar área").first.click()
            box = owner.locator("dialog")
            box.get_by_label("Nombre").fill(name)
            box.get_by_label("Mínimo").fill(str(low))
            box.get_by_label("Máximo").fill(str(high))
            box.get_by_role("button", name="Agregar área").click()
            expect(owner.get_by_role("heading", name=name)).to_be_visible()
            for job in jobs:
                owner.get_by_role("button", name=f"Acciones de {name}").click()
                owner.get_by_role("menuitem", name="Agregar puesto").click()
                box.get_by_label("Nombre del puesto").fill(job)
                box.get_by_role("button", name="Agregar puesto").click()
                expect(owner.locator(".dept", has=owner.get_by_role("heading", name=name)).get_by_text(job, exact=True)).to_be_visible()
        for role in self.api(owner, "GET", f"/branch/{branch}/roles"):
            roles[role["name"]] = role["id"]
        self.emojis(owner)
        owner.get_by_role("button", name="Acciones de Salón").click()
        owner.get_by_role("menuitem", name="Horas pico").click()
        owner.get_by_role("button", name="Agregar franja").click()
        for day in ("viernes", "sábado"):
            owner.get_by_label(day, exact=True).check(force=True)
        owner.locator("dialog").get_by_label("Desde").fill("19:00")
        owner.locator("dialog").get_by_label("Hasta").fill("21:00")
        owner.locator("dialog").get_by_label("Mínimo de personas").fill("2")
        owner.locator("dialog").get_by_role("button", name="Guardar").click()
        expect(owner.get_by_text("Horas pico de Salón guardadas.")).to_be_visible()
        self.done("The owner creates areas, roles and rush hours", owner)

        self.go(owner, "/equipo")
        owner.get_by_role("button", name="Agregar persona").first.click()
        owner.get_by_label("Nombre y apellido").fill(TEAM[0][0])
        owner.get_by_label("Horas por mes").fill("160")
        owner.get_by_label(re.compile("Valor hora")).fill("14,50")
        owner.locator("dialog").get_by_label("Cocinero").check()
        owner.locator("dialog").get_by_role("button", name="Agregar al equipo").click()
        expect(owner.get_by_role("link", name=TEAM[0][0])).to_be_visible()
        for name, job in TEAM[1:]:
            person = self.api(owner, "POST", "/employee/", {"name": name, "monthly_hours": 160, "hourly_wage": 13.9, "branch_id": branch})
            self.api(owner, "POST", f"/employee/{person['id']}/role/{roles[job]}")
        people = {person["name"]: person["id"] for person in self.api(owner, "GET", f"/branch/{branch}/employees")}
        owner.reload()
        lucia = f"lucia-{self.stamp}@example.com"
        owner.get_by_role("button", name="Acciones de Lucía Fernández").click()
        owner.get_by_role("menuitem", name="Dar acceso a la app").click()
        owner.locator("dialog").get_by_label("Correo").fill(lucia)
        owner.locator("dialog").get_by_role("button", name="Crear acceso").click()
        expect(owner.get_by_text(f"Mandamos la invitación a {lucia}")).to_be_visible()
        owner.locator("dialog").get_by_role("button", name="Listo").click()
        self.go(owner, f"/equipo/persona?id={people['Jonas Klein']}")
        owner.get_by_role("button", name="Cambiar el acceso a la app").click()
        owner.get_by_label("En qué idioma lo va a ver").select_option("de")
        owner.locator("dialog").get_by_role("button", name="Crear acceso").click()
        invitation = owner.get_by_role("textbox", name="Enlace de invitación").input_value()
        self.done("Employees are invited, with and without email", owner)
        owner.locator("dialog").get_by_role("button", name="Listo").click()
        # Whoever looks at the link of somebody else reads it in that language, and goes back to their own
        owner.goto(invitation)
        expect(owner.get_by_role("heading", name="Hallo Jonas")).to_be_visible()
        self.go(owner, "/equipo")
        expect(owner.get_by_role("heading", name="Equipo", exact=True)).to_be_visible()

        phone = {"viewport": {"width": 390, "height": 844}, "device_scale_factor": 2, "has_touch": True}
        first = self.page("Lucía", **phone)
        first.goto(self.link("invitacion", lucia))
        expect(first.get_by_role("heading", name="Hola, Lucía")).to_be_visible()
        first.reload()  # the link still works until it is used
        first.get_by_label("Contraseña nueva", exact=True).fill(PASSWORD)
        first.get_by_label(re.compile("^Repetí la contraseña")).fill(PASSWORD)
        first.get_by_role("button", name="Ver mis turnos").click()
        expect(first.get_by_text("No tenés turnos publicados de acá en adelante")).to_be_visible()
        second = self.page("Jonas", **{**phone, "locale": "de-DE"})
        second.goto(invitation)
        expect(second.get_by_role("heading", name="Hallo Jonas")).to_be_visible()
        for box in second.locator("input[type=password]").all():
            box.fill(PASSWORD)
        second.locator("button[type=submit]").click()
        expect(second.get_by_text("Diese Woche ist noch nicht veröffentlicht")).to_be_visible()
        self.done("Employees activate their accounts, one of them in German", second)

        manager_mail = f"encargado-{self.stamp}@example.com"
        self.go(owner, "/ajustes?seccion=permisos")
        owner.get_by_role("button", name="Agregar encargado").click()
        owner.locator("dialog").get_by_label("Correo").fill(manager_mail)
        owner.locator("dialog").get_by_role("button", name="Crear acceso").click()
        temporary = owner.get_by_label("Contraseña temporal").inner_text()
        owner.get_by_role("button", name="Ya la guardé").click()
        manager = self.page("manager")
        manager.goto(self.link("verificar", manager_mail))
        manager.get_by_label("Tu contraseña").fill(temporary)
        manager.get_by_role("button", name="Verificar", exact=True).click()
        manager.get_by_role("link", name="Entrar").click()
        self.sign_in(manager, manager_mail, temporary)
        manager.get_by_label("Contraseña temporal", exact=True).fill(temporary)
        manager.get_by_label("Contraseña nueva", exact=True).fill(PASSWORD + "-2")
        manager.get_by_label(re.compile("^Repetí la contraseña")).fill(PASSWORD + "-2")
        manager.get_by_role("button", name="Guardar y entrar").click()
        # Of the guide, a manager only sees the tour
        expect(manager.get_by_role("heading", name="Listo: tu sucursal ya está armada")).to_be_visible()
        manager.get_by_role("button", name="Saltear el recorrido").click()
        expect(manager.locator(".tour")).to_have_count(0)
        self.go(manager, "/guia")
        expect(manager.get_by_role("heading", name="La guía es para el dueño")).to_be_visible()
        self.go(manager, "/disponibilidad")
        manager.get_by_role("button", name="Cargar ausencia").first.click()
        manager.get_by_label("Persona", exact=True).select_option(label="Marco Rossi")
        manager.locator("dialog").get_by_label("Desde").fill(str(self.monday))
        manager.locator("dialog").get_by_label("Hasta").fill(str(self.monday + timedelta(days=1)))
        manager.locator("dialog").get_by_role("button", name="Bloquear días").click()
        expect(manager.get_by_text("Vacaciones: 2 días de Marco Rossi.")).to_be_visible()
        expect(manager.locator("dialog")).to_have_count(0)
        self.done("A manager gets access and records an absence", manager)

        self.demand(manager, branch)
        self.done("How many people each hour needs", manager)

        self.go(manager, f"/planificador?semana={self.monday}")
        manager.get_by_role("button", name="Generar y guardar").click()
        expect(manager.get_by_text("Semana generada")).to_be_visible(timeout=90000)
        self.done("The manager generates a week", manager)

        path = f"/branch/{branch}/shifts?from={self.monday}&to={self.monday + timedelta(days=6)}"
        shifts = self.api(manager, "GET", path)
        assert not [shift for shift in shifts if shift["employee_id"] == people["Marco Rossi"] and shift["date"] <= str(self.monday + timedelta(days=1))]
        assert self.api(first, "GET", f"/me/shifts?from={self.monday}&to={self.monday + timedelta(days=6)}") == [], "The draft is not shown"
        self.go(manager, f"/semana?semana={self.monday}")
        expect(manager.get_by_text("Borrador: el equipo todavía no ve esta semana")).to_be_visible()
        mine = next(shift for shift in shifts if shift["employee_id"] == people["Lucía Fernández"])
        self.go(manager, f"/semana?semana={self.monday}&turno={mine['id']}")
        # With the keyboard, one hour less: what a program writes in the field does not count as an edit of whoever plans.
        end, fixed = manager.locator("dialog").get_by_label("Salida"), manager.locator("dialog").get_by_label("Turno fijo")
        end.press("ArrowDown")
        if end.input_value() == mine["end_date_time"][11:16]:  # WebKit out of a Mac has no such field, only a text
            end.fill("%02d:%s" % (int(mine["end_date_time"][11:13]) - 1, mine["end_date_time"][14:16]))
            fixed.check()
        expect(fixed).to_be_checked()
        manager.locator("dialog").get_by_role("button", name="Guardar turno").click()
        expect(manager.get_by_text("Turno guardado.")).to_be_visible()
        assert self.api(manager, "GET", f"/shift/{mine['id']}")["is_pinned"]
        self.done("The manager corrects the draft", manager)
        self.pay(manager, branch, people)
        self.done("A salary and a bonus: every screen shows the same cost", manager)
        self.go(manager, f"/semana?semana={self.monday}")

        manager.get_by_role("button", name="Publicar semana").click()
        manager.get_by_text("Ver los cambios").wait_for()
        accept = manager.locator("dialog input[type=checkbox]")
        assert accept.count() == 0, "A generated week meets the rules"
        manager.get_by_text(re.compile(r"^Por debajo de su contrato \(\d+\)$")).click()
        expect(manager.get_by_text("Según el contrato, estas horas pueden tener que pagarse igual.")).to_be_visible()
        self.done("The review before publishing", manager)
        manager.locator("dialog").get_by_role("button", name="Publicar", exact=True).click()
        expect(manager.get_by_text("Versión 1 publicada")).to_be_visible()
        manager.locator("dialog").get_by_role("button", name="Listo").click()
        expect(manager.get_by_text("Semana publicada", exact=True)).to_be_visible()
        expect(manager.get_by_text("Es un borrador")).to_have_count(0)
        self.done("The manager publishes the week", manager)

        assert self.mails(lucia) >= 2, "Lucía is told by email"
        first.reload()
        expect(first.get_by_text("Hay turnos nuevos")).to_be_visible()
        self.done("Employees are told", first)

        first.get_by_role("link", name="Ver la semana").click()
        expect(first.locator(".my-week .has-shift").first).to_be_visible()
        shown = first.locator(".my-time").all_inner_texts()
        own = [shift for shift in self.api(manager, "GET", path) if shift["employee_id"] == people["Lucía Fernández"]]
        assert len(shown) == len(own), (shown, own)
        self.go(second, f"/mis-turnos?semana={self.monday}")
        expect(second.get_by_text("Veröffentlicht: ")).to_be_visible()
        expect(second.get_by_role("heading", name="Nächste Schicht")).to_be_visible()
        self.done("Employees see their week on a phone", second)

        self.go(first, "/mis-pedidos")
        off = self.monday + timedelta(days=21)
        first.get_by_role("button", name="Nuevo pedido").click()
        first.locator("dialog").get_by_label("Desde").fill(str(off))
        first.locator("dialog").get_by_label("Hasta").fill(str(off + timedelta(days=4)))
        first.locator("dialog").get_by_label("Nota").fill("Viaje familiar")
        first.get_by_role("button", name="Mandar pedido").click()
        expect(first.get_by_text("Esperando respuesta")).to_be_visible()
        self.done("An employee asks for holidays", first)

        manager.reload()
        manager.get_by_role("button", name=re.compile("^Avisos")).click()
        manager.get_by_role("link", name=re.compile("Lucía Fernández pide vacaciones")).click()
        manager.get_by_role("button", name="Aprobar el pedido de Lucía Fernández", exact=True).click()
        manager.locator("dialog").get_by_label("Respuesta").fill("¡Buen viaje!")
        manager.locator("dialog").get_by_role("button", name="Aprobar", exact=True).click()
        expect(manager.get_by_text("Pedido aprobado. Los días quedaron bloqueados.")).to_be_visible()
        assert len([lock for lock in self.api(manager, "GET", f"/employee/{people['Lucía Fernández']}/lock")]) == 5
        first.reload()
        expect(first.get_by_text("¡Buen viaje!")).to_be_visible()
        self.done("A manager approves it and the days are blocked", manager)

        told, silent = self.mails(lucia), self.api(second, "GET", "/me/notifications")
        self.go(manager, f"/semana?semana={self.monday}&turno={own[-1]['id']}")
        manager.locator("dialog").get_by_role("button", name="Borrar turno").click()
        manager.locator("dialog").last.get_by_role("button", name="Borrar turno").click()
        expect(manager.get_by_text("1 cambio sin publicar")).to_be_visible()
        assert len(self.api(first, "GET", f"/me/shifts?from={self.monday}&to={self.monday + timedelta(days=6)}")) == len(own), "What was published stays"
        self.done("The manager changes a week that is published", manager)

        manager.get_by_role("button", name="Revisar y publicar").click()
        manager.get_by_text("Ver los cambios (1)").wait_for()
        manager.locator("dialog").get_by_role("button", name="Publicar", exact=True).click()
        expect(manager.get_by_text("Versión 2 publicada")).to_be_visible()
        self.go(first, "/mis-turnos")
        first.reload()
        expect(first.get_by_text("Cambiaron tus turnos")).to_be_visible()
        gone = date.fromisoformat(own[-1]["date"])
        expect(first.get_by_text(re.compile(rf"Días que cambian: \S+ {gone.day}/{gone.month}\."))).to_be_visible()
        for _ in range(50):
            if self.mails(lucia) > told:
                break
            time.sleep(0.2)
        assert self.mails(lucia) == told + 1
        assert self.api(second, "GET", "/me/notifications") == silent, "Whoever does not change is not told"
        self.done("Only the employee whose shifts change is told", first)

        self.preferences(manager, branch, people)
        self.done("Management and what somebody prefers", manager)
        self.swap(manager, branch, people)
        self.done("Two people swap their shifts", manager)
        self.absences(manager, branch, people)
        self.done("Absences of several days and people at once", manager)

        self.go(owner, "/ajustes?seccion=reglas")
        owner.get_by_label("¿Cuánto puede durar un turno, con la pausa incluida?").select_option(label="Hasta 9 horas")
        expect(owner.get_by_text("Quien entra a las 10:00 sale, como tarde, a las 19:00.").first).to_be_visible()
        owner.get_by_role("button", name="Guardar reglas").click()
        expect(owner.get_by_text(RULES_SAVED)).to_be_visible()
        assert self.api(owner, "GET", "/auth/me")["settings"]["max_shift_minutes"] == 540
        self.go(owner, "/ajustes?seccion=actividad")
        expect(owner.get_by_text("Publicó una semana").first).to_be_visible()
        self.done("The owner changes the rules and sees who did what", owner)

        self.clock(owner, manager, first, people)
        self.done("Marking the hours: only at the branch, and what cannot be checked is approved", manager)
        self.worked(manager, first, people)
        self.done("The manager writes, corrects, rejects and downloads hours", manager)
        self.cover(manager, first, branch, people, roles, mine)
        self.done("Somebody does not come: the team is asked, and the shift passes to who covers it", first)
        self.choices(manager, first, second, branch, people, roles)
        self.done("Several can, somebody comes after all, and nobody can", manager)

        self.neighbour(manager, first, branch, people, mine)
        self.guide()
        if self.claude:
            self.chat()

    def guide(self):
        """An account that has just been created, up to its first week, without looking for anything in the settings."""
        page = self.page("guide")
        self.sign_up(page, "La Terraza", f"terraza-{self.stamp}@example.com")
        page.get_by_label("¿Dónde queda?").fill("Hafenstr. 3")
        page.get_by_role("button", name="Empezar").click()
        title = lambda name, level=1: page.get_by_role("heading", name=name, level=level, exact=True)
        forward = lambda: page.get_by_role("button", name="Seguir", exact=True).click()
        self.questions(page)
        for day in ("miércoles", "jueves", "viernes", "sábado", "domingo"):
            page.get_by_label(day, exact=True).check(force=True)
        page.get_by_label("Abre", exact=True).fill("17:00")
        page.get_by_label("Cierra", exact=True).fill("01:00")
        page.get_by_role("button", name="Armar la semana").click()
        expect(page.locator(".hours-editor")).to_be_visible()
        forward()
        expect(title("Áreas y puestos")).to_be_visible()
        for area in ("Cocina", "Salón"):
            page.get_by_role("button", name=area, exact=True).click()
        page.get_by_label("Otra área").fill("Terraza")
        page.get_by_role("button", name="Agregar esa área").click()
        page.get_by_label("Agregar un puesto en Terraza").fill("Runner")
        page.get_by_label("Máximo de personas a la vez en Terraza").fill("2")

        # It is left halfway: the panel offers it, and it goes on at the same place with the same answers
        self.go(page, "/equipo")
        expect(title("Equipo")).to_be_visible()
        self.go(page, "/panel")
        page.get_by_role("link", name="Abrir la guía").click()
        expect(title("Áreas y puestos")).to_be_visible()
        expect(page.get_by_label("Máximo de personas a la vez en Terraza")).to_have_value("2")
        page.get_by_label("Agregar un puesto en Terraza").fill("Runner")
        forward()
        expect(title("Quién dirige el turno")).to_be_visible()
        page.go_back()
        expect(title("Áreas y puestos")).to_be_visible()
        expect(page.locator(".guide-area", has=page.get_by_role("heading", name="Terraza")).get_by_text("Runner", exact=True)).to_be_visible()
        page.go_forward()
        expect(title("Quién dirige el turno")).to_be_visible()
        # The same guide in two tabs: the one that stayed behind says it instead of overwriting
        behind = page.context.new_page()
        behind.goto(f"{self.url}/#/guia")
        expect(behind.get_by_role("heading", name="Quién dirige el turno", level=1)).to_be_visible()
        page.get_by_label("Sí, un encargado").check()
        forward()
        expect(title("Días intensos")).to_be_visible()
        page.get_by_role("group", name="Cómo son casi todos los días").get_by_role("button", name="Normal").click()
        page.get_by_label("Cómo es el sábado").select_option("3")
        behind.get_by_label("No, o no hace falta").check()
        expect(behind.get_by_role("heading", name="La guía cambió en otro lado")).to_be_visible()
        behind.close()
        forward()
        expect(title("Reglas de turnos")).to_be_visible()
        page.get_by_role("button", name="Ver el resumen").first.click()
        expect(title("Resumen")).to_be_visible()
        expect(page.get_by_text(re.compile("^Son unas .* de trabajo por semana"))).to_be_visible()
        branch = self.api(page, "GET", "/branch/")[0]["id"]
        assert not self.api(page, "GET", f"/branch/{branch}/areas")  # nothing yet
        self.done("The guide asks how a new restaurant works, and can be left and resumed", page)

        page.get_by_role("button", name="Confirmar y configurar").click()
        tour = page.locator(".tour")
        expect(tour.get_by_role("heading", name="Listo: tu sucursal ya está armada")).to_be_visible()
        base = self.api(page, "GET", f"/branch/{branch}/base?since={self.monday}")
        assert [area["name"] for area in base["areas"]] == ["Cocina", "Salón", "Terraza", "Management"]
        assert [day["is_closed"] for day in base["settings"]] == [True, True] + [False] * 5 and base["settings"][5]["level"] == 3
        self.first_week(page, branch, base["roles"])
        self.done("With what it set up, the tour goes from the first person to the first week", page)

        # Another branch opens it again, without asking for what belongs to the company. Skipped, it does not come back by itself
        self.go(page, "/ajustes?seccion=sucursales")
        page.get_by_role("button", name="Agregar sucursal").click()
        box = page.locator("dialog")
        box.get_by_label("Dirección").fill("Marktplatz 1")
        box.get_by_role("button", name="Agregar sucursal").click()
        self.questions(page)
        expect(page.get_by_text("Paso 1 de 5")).to_be_visible()
        page.get_by_role("button", name="Saltear la guía").click()
        expect(title("Antes de generar la semana", 2)).to_be_visible()
        page.reload()
        expect(title("Antes de generar la semana", 2)).to_be_visible()
        # And in the first one it neither repeats nor changes anything
        self.go(page, f"/ajustes?seccion=guia&sucursal={branch}")
        page.get_by_role("link", name="Abrir la guía").click()
        expect(title("Áreas y puestos").or_(title("Preparemos La Terraza"))).to_be_visible()
        expect(page.get_by_text("Ya tenés Cocina, Salón, Terraza y Management.")).to_be_visible()
        page.get_by_role("button", name="Ver el resumen").first.click()
        expect(page.get_by_role("heading", name="Esta sucursal ya está configurada")).to_be_visible()
        after = self.api(page, "GET", f"/branch/{branch}/base?since={self.monday}")
        assert (after["areas"], after["roles"], after["settings"]) == (base["areas"], base["roles"], base["settings"])
        self.done("The guide opens for another branch, can be skipped, and never repeats what is there", page)

    def first_week(self, page, branch, roles):
        """What comes after confirming: the tour, up to a week with shifts."""
        tour, box, title = page.locator(".tour"), page.locator("dialog"), page.get_by_role("heading", name="Planificador", level=1, exact=True)
        for _ in range(2):
            tour.get_by_role("button", name="Siguiente").click()
        tour.get_by_role("button", name="Abrir el formulario").click()
        box.get_by_label("Nombre y apellido").fill("Persona 1")
        box.get_by_label("Horas por mes").fill("170")
        for role in roles:
            box.get_by_label(role["name"]).first.check()
        box.get_by_role("button", name="Agregar al equipo").click()
        expect(tour.get_by_role("heading", name="Ya tenés 1 persona")).to_be_visible()
        for number in range(2, 13):
            person = self.api(page, "POST", "/employee/", {"name": f"Persona {number}", "monthly_hours": 170, "branch_id": branch})
            for role in roles:
                self.api(page, "POST", f"/employee/{person['id']}/role/{role['id']}")
        page.reload()
        expect(tour.get_by_role("heading", name="Ya tenés 12 personas")).to_be_visible()
        tour.get_by_role("button", name="Siguiente").click()
        expect(title).to_be_visible()
        page.get_by_role("button", name="Generar y guardar").click()
        expect(page.get_by_role("heading", name="Mirá cómo quedó")).to_be_visible(timeout=60000)
        assert self.api(page, "GET", f"/branch/{branch}/schedule/{self.monday if date.today().weekday() else date.today()}")["shifts"]
        tour.get_by_role("button", name="Terminar").click()
        expect(tour).to_have_count(0)
        page.reload()
        expect(title).to_be_visible()
        expect(tour).to_have_count(0)

    def chat(self):
        """The same by talking, with everything that can go wrong on the way."""
        page = self.page("chat")
        self.sign_up(page, "El Fogón", f"fogon-{self.stamp}@example.com")
        page.get_by_label("¿Dónde queda?").fill("Rheinstr. 8")
        page.get_by_role("button", name="Empezar").click()
        field, submit, log = page.get_by_label("Tu mensaje"), page.get_by_role("button", name="Enviar"), page.get_by_role("log")
        side = lambda name: page.locator(".guide-parts li", has_text=name)
        expect(log.get_by_text("Soy el asistente automático")).to_be_visible()
        self.claude.asked.clear()

        self.claude.next = [{
            "wait": 1.5, "days": on("monday", state="closed") + on("tuesday wednesday thursday friday sunday", state="open", opens="17:00", closes="01:00") + on("saturday", state="open", opens="17:00", closes="01:00", level="busy"),
            "reply": "Los sábados son los fuertes, entonces.\n¿Qué áreas tenés? <img src=x onerror=alert(1)>",
        }]
        field.fill("Abrimos de martes a domingo, de 17 a 1.")
        field.press("Shift+Enter")
        field.press_sequentially("Los sábados explota")
        field.press("Enter")
        expect(log.get_by_text("Pensando…")).to_be_visible()
        expect(page.get_by_role("button", name="Prefiero responder preguntas")).to_have_attribute("aria-disabled", "true")
        expect(log.get_by_text("<img src=x onerror=alert(1)>")).to_be_visible()  # it is only text
        expect(field).to_have_value("")
        expect(field).to_be_focused()
        expect(side("Días y horarios")).to_contain_text("Lunes: cerrado")
        assert self.claude.asked[-1]["messages"][0] == {"role": "user", "content": "Abrimos de martes a domingo, de 17 a 1.\nLos sábados explota"}

        # It fails, twice because it is tried again: what was written is not lost, and it can be sent once more
        self.claude.next = [500, 500]
        field.fill("Cocina y salón")
        submit.click()
        expect(page.get_by_text("El asistente no está disponible en este momento.")).to_be_visible()
        expect(field).to_have_value("Cocina y salón")
        self.claude.next = [{"areas": [place("Cocina", roles=["Cocinero"], minimum=1, maximum=3), place("Salón", roles=["Mozo"], minimum=1, maximum=3, suggested=["staff"])], "reply": "Para el salón te sugiero de 1 a 3 personas."}]
        submit.click()
        expect(log.get_by_text("Para el salón te sugiero de 1 a 3 personas.")).to_be_visible()
        expect(log.get_by_text("Cocina y salón", exact=True)).to_have_count(1)
        expect(side("Áreas y puestos").get_by_text("Sugerido")).to_be_visible()

        # Left halfway, it goes on where it was. The questions and the chat write the same answers
        page.reload()
        expect(log.get_by_text("Para el salón te sugiero de 1 a 3 personas.")).to_be_visible()
        side("Áreas y puestos").get_by_role("button").click()
        page.get_by_label("Máximo de personas a la vez en Salón").fill("4")
        page.get_by_role("button", name="Volver a la charla").click()
        self.claude.next = [{"days": on("tuesday wednesday thursday friday sunday", level="normal"), "management": {**MANAGEMENT, "needed": "yes", "roles": ["Encargado"], "minimum": 1, "maximum": 1}, "unclear": ["Si el domingo cierran antes"], "reply": "¿El domingo cierran antes?"}]
        field.fill("Los demás normales. Siempre hay un encargado")
        submit.click()
        expect(log.get_by_text("¿El domingo cierran antes?")).to_be_visible()
        assert '"maximum": 4' in self.claude.asked[-1]["messages"][-1]["content"]
        self.claude.next = [{"rules": {**RULES, "change": "set", "agreed": True}, "ready": True, "reply": "Ya está todo. Mirá el resumen."}]
        field.fill("No, igual. Las reglas de siempre")
        submit.click()
        expect(log.get_by_text("Ya está todo. Mirá el resumen.")).to_be_visible()
        branch = self.api(page, "GET", "/branch/")[0]["id"]
        assert not self.api(page, "GET", f"/branch/{branch}/areas")  # talking sets up nothing
        self.done("The same guide by chatting: it fills in the same summary, and a failure loses nothing", page)

        page.locator(".chat").get_by_role("button", name="Ver el resumen").click()
        expect(page.get_by_role("heading", name="Resumen", level=1)).to_be_visible()
        page.get_by_role("button", name="Confirmar y configurar").click()
        expect(page.locator(".tour").get_by_role("heading", name="Listo: tu sucursal ya está armada")).to_be_visible()
        base = self.api(page, "GET", f"/branch/{branch}/base?since={self.monday}")
        assert [(area["name"], area["minimum_staff"], area["maximum_staff"]) for area in base["areas"]] == [("Cocina", 1, 3), ("Salón", 1, 4), ("Management", 1, 1)]
        assert [day["is_closed"] for day in base["settings"]] == [True] + [False] * 6 and base["settings"][5]["level"] == 3
        self.first_week(page, branch, base["roles"])
        self.done("What was said in the chat is enough to generate the first week", page)

        # In another branch it knows nothing of the team. When the company has spent its share, it goes on with the questions
        other = self.api(page, "POST", "/branch/", {"address": "Seestr. 4", "company_id": self.api(page, "GET", "/auth/me")["company"]["id"]})["id"]
        self.go(page, f"/guia?sucursal={other}")
        page.reload()
        expect(log.get_by_text("Soy el asistente automático")).to_be_visible()
        self.claude.next = [{"days": on("monday", state="closed"), "tokens": 60_000, "reply": "Los lunes no, entonces."}]
        field.fill("Los lunes cerramos")
        submit.click()
        expect(page.get_by_text("Por ahora no se puede seguir charlando.")).to_be_visible()
        assert "Persona" not in str(self.claude.asked[-1])
        expect(field).to_be_hidden()
        page.get_by_role("button", name="Seguir con las preguntas").click()
        expect(page.get_by_role("heading", name="¿Qué días abrís y a qué hora?", level=2)).to_be_visible()
        expect(side("Días y horarios")).to_contain_text("Sugerido")  # what they did not say, and nothing else
        expect(side("Días y horarios")).to_contain_text("Lunes: cerrado")
        self.done("At its limit, the chat hands over to the questions with what it already knows", page)

    def clock(self, owner, manager, employee, people):
        """At the branch it is enough to press a button. From far away, only a manager can accept it."""
        place, far = {"latitude": 49.4875, "longitude": 8.466}, {"latitude": 49.4975, "longitude": 8.466}
        self.go(owner, "/ajustes?seccion=fichaje")
        owner.get_by_label("El equipo marca sus horas").check(force=True)
        owner.get_by_label("Ubicación de la sucursal").fill("49,4875; 8,466")
        expect(owner.get_by_label("Hasta qué distancia vale")).to_have_value("50")
        owner.get_by_role("button", name="Guardar", exact=True).click()
        expect(owner.get_by_text("Listo: el equipo ya puede marcar sus horas.")).to_be_visible()

        employee.context.grant_permissions(["geolocation"], origin=self.url)
        employee.context.set_geolocation({**far, "accuracy": 10})
        self.go(employee, "/mis-turnos")
        employee.reload()
        employee.get_by_role("button", name="Marcar entrada").click()
        expect(employee.get_by_text(re.compile(r"Estás a unos 1\.?1\d\d metros de la sucursal"))).to_be_visible()
        assert self.api(employee, "GET", "/me/clock")["entry"] is None
        employee.context.set_geolocation({**place, "accuracy": 10})
        employee.get_by_role("button", name="Probar de nuevo").click()
        expect(employee.get_by_role("heading", name="Estás trabajando")).to_be_visible()
        employee.get_by_role("button", name="Empezar una pausa").click()
        expect(employee.get_by_role("heading", name="Estás en pausa")).to_be_visible()
        employee.get_by_role("button", name="Terminar la pausa").click()
        expect(employee.get_by_role("heading", name="Estás trabajando")).to_be_visible()

        # The place is asked for again when leaving. Far away, it stays noted and waits
        employee.context.set_geolocation({**far, "accuracy": 10})
        employee.get_by_role("button", name="Marcar salida").click()
        employee.locator("dialog").get_by_role("button", name="Marcar salida").click()
        employee.get_by_role("button", name="Pedir aprobación").click()
        expect(employee.get_by_role("heading", name="Ya marcaste la salida")).to_be_visible()
        self.go(manager, "/horas")
        expect(manager.get_by_role("heading", name="1 fichada espera tu aprobación")).to_be_visible()
        manager.get_by_role("button", name="Aprobar la fichada de Lucía Fernández", exact=True).click()
        expect(manager.get_by_role("heading", name="1 fichada espera tu aprobación")).to_have_count(0)
        entries = self.api(employee, "GET", f"/me/time?from={date.today() - timedelta(days=1)}&to={date.today()}")
        assert "latitude" not in str(entries) and "49.4" not in str(entries), entries

    def cover(self, manager, employee, branch, people, roles, model):
        """The week after the story: who is ill is never named to the rest, and keeps those hours apart."""
        monday = self.monday + timedelta(days=14)
        day = monday + timedelta(days=2)
        shift = self.api(manager, "POST", "/shift/", {"start_date_time": f"{day}T11:00:00", "end_date_time": f"{day}T17:00:00", "date": str(day), "role_id": roles["Cocinero"], "employee_id": people["Marco Rossi"]})
        week = f"/branch/{branch}/schedule/{monday}"
        self.api(manager, "POST", f"{week}/publish", {"revision": self.api(manager, "GET", week)["revision"], "accept_issues": True})
        self.go(manager, f"/semana?semana={monday}&turno={shift['id']}")
        manager.get_by_role("button", name="No viene: buscar quién cubra").click()
        box = manager.locator("dialog").last
        expect(box.get_by_role("heading", name="Marco Rossi no viene")).to_be_visible()
        expect(box.get_by_label(re.compile("^Lucía Fernández"))).to_be_checked()
        send = box.get_by_role("button", name=re.compile("^Preguntarle a 1 persona"))
        send.click()
        expect(box.get_by_text("Elegí por qué no viene.")).to_be_visible()  # nobody is ill by default
        box.get_by_label("Por enfermedad").check()
        send.click()
        expect(box.get_by_text("Todavía nadie dijo que puede.")).to_be_visible()

        self.go(employee, "/mis-turnos")
        employee.reload()
        card = employee.locator(".cover-card")
        expect(card.get_by_role("heading", name=re.compile("cubrir"))).to_be_visible()
        assert "Marco" not in employee.locator("body").inner_text() and "nferm" not in str(self.api(employee, "GET", "/me/covers"))
        card.get_by_role("button", name="Sí, puedo").click()
        expect(card.get_by_role("heading", name="Dijiste que podés cubrir")).to_be_visible()

        manager.reload()
        manager.get_by_role("button", name="Elegir quién cubre").click()
        manager.locator("dialog").get_by_role("button", name="Confirmar a Lucía Fernández").click()
        manager.locator("dialog").last.get_by_role("button", name="Confirmar", exact=True).click()
        expect(manager.get_by_text("Listo: Lucía Fernández cubre el turno.")).to_be_visible()
        saved = self.api(manager, "GET", f"/branch/{branch}/shifts?from={day}&to={day}")
        assert [item["employee_id"] for item in saved] == [people["Lucía Fernández"]], saved
        locks = [(lock["locked_date"], lock["lock_reason"], lock["missed_minutes"]) for lock in self.api(manager, "GET", f"/employee/{people['Marco Rossi']}/lock")]
        assert (str(day), "sick", 360) in locks or (str(day), "sick", 330) in locks, locks
        employee.reload()
        expect(card.get_by_role("heading", name="Vas a cubrir este turno")).to_be_visible()
        assert self.api(employee, "GET", f"/me/shifts?from={day}&to={day}"), "It is already published"

    def worked(self, manager, employee, people):
        before = date.today() - timedelta(days=1)
        self.go(manager, "/horas?ver=dias&vista=mes" + f"&mes={before:%Y-%m}")
        manager.get_by_role("button", name="Agregar horas").click()
        box = manager.locator("dialog")
        box.get_by_label("Persona", exact=True).select_option(label="Jonas Klein")
        box.get_by_label("Día", exact=True).fill(str(before))
        box.get_by_label("Entrada", exact=True).fill("10:00")
        box.get_by_label("Salida", exact=True).fill("16:00")
        box.get_by_label("Nota").fill("Olvidó el teléfono")
        box.get_by_role("button", name="Agregar horas").click()
        expect(manager.get_by_text("Horas agregadas.")).to_be_visible()
        manager.get_by_role("button", name=re.compile("^Corregir las horas de Jonas Klein")).click()
        box.get_by_label("Salida", exact=True).fill("15:30")
        box.get_by_role("button", name="Guardar").click()
        expect(manager.get_by_text("Horas guardadas.")).to_be_visible()
        row = manager.get_by_role("row", name=re.compile("Jonas Klein"))
        expect(row).to_contain_text("10:00 – 15:30")
        with manager.expect_download() as download:
            manager.get_by_role("button", name="Descargar", exact=True).click()
        table = pathlib.Path(download.value.path()).read_text(encoding="utf-8-sig")
        assert "Jonas Klein" in table and "15:30" in table and "Olvidó el teléfono" in table, table

        # Without the answer of the server the card says so, and trying again is enough
        employee.route("**/me/clock", lambda route: route.abort())
        self.go(employee, "/mis-turnos")
        employee.reload()
        employee.get_by_role("button", name="Reintentar").first.wait_for()
        employee.unroute("**/me/clock")
        employee.get_by_role("button", name="Reintentar").first.click()
        employee.get_by_role("button", name="Marcar entrada").click()
        employee.get_by_role("button", name="Pedir aprobación").click()
        expect(employee.get_by_text("Tu encargado tiene que aprobar esta entrada.")).to_be_visible()
        employee.get_by_role("button", name="Marcar salida").click()
        employee.locator("dialog").get_by_role("button", name="Marcar salida").click()
        employee.get_by_role("button", name="Pedir aprobación").click()
        expect(employee.get_by_text("Salida anotada. Tu encargado la tiene que aprobar.")).to_be_visible()
        self.go(manager, "/horas")
        manager.reload()
        manager.get_by_role("button", name="No aprobar la fichada de Lucía Fernández").click()
        manager.locator("dialog").get_by_role("button", name="No aprobar", exact=True).click()
        expect(manager.get_by_text("Listo, no suma horas.")).to_be_visible()
        self.go(employee, "/mis-horas")
        expect(employee.get_by_text("No aprobada")).to_be_visible()

    def choices(self, manager, one, other, branch, people, roles):
        """One more week. Lucía can also serve tables, so two people with the application can take the same shift."""
        monday = self.monday + timedelta(days=28)
        days = [monday + timedelta(days=n) for n in (2, 3)]
        self.api(manager, "POST", f"/employee/{people['Lucía Fernández']}/role/{roles['Camarero']}")
        made = [
            self.api(manager, "POST", "/shift/", {"start_date_time": f"{day}T11:00:00", "end_date_time": f"{day}T17:00:00", "date": str(day), "role_id": roles[role], "employee_id": people[name]})
            for day, role, name in ((days[0], "Camarero", "Sofía Ríos"), (days[1], "Camarero", "Paula Núñez"), (days[0], "Cocinero", "Marco Rossi"))
        ]
        week = f"/branch/{branch}/schedule/{monday}"
        self.api(manager, "POST", f"{week}/publish", {"revision": self.api(manager, "GET", week)["revision"], "accept_issues": True})
        box = manager.locator("dialog").last

        def away(shift):
            self.go(manager, f"/semana?semana={monday}&turno={shift['id']}")
            manager.get_by_role("button", name="No viene: buscar quién cubra").click()

        # Both say yes; whoever is not chosen is told
        away(made[0])
        box.get_by_label("Por enfermedad").check()
        box.get_by_role("button", name=re.compile("^Preguntarles a 2 personas")).click()
        for page, answer in ((one, "Sí, puedo"), (other, "Ja, ich kann")):
            self.go(page, "/mis-turnos")
            page.reload()
            page.locator(".cover-card.is-new").get_by_role("button", name=answer).click()
            expect(page.locator(".cover-card.is-new")).to_have_count(0)
        expect(box.get_by_text("2 personas pueden.")).to_be_visible(timeout=25000)  # without touching anything
        box.get_by_role("button", name="Confirmar a Lucía Fernández").click()
        manager.locator("dialog").last.get_by_role("button", name="Confirmar", exact=True).click()
        expect(manager.get_by_text("Listo: Lucía Fernández cubre el turno.")).to_be_visible()
        expect(manager.locator("dialog")).to_have_count(0)
        assert manager.evaluate("document.activeElement !== document.body"), "The keyboard goes on from somewhere"
        other.reload()
        expect(other.get_by_text("Deine Leitung sucht für diese Schicht niemanden mehr. Danke für dein Angebot.")).to_be_visible()

        # They come after all: nothing is left of the absence
        away(made[1])
        box.get_by_label("Por otro motivo").check()
        box.get_by_role("button", name=re.compile("^Preguntar")).click()
        box.get_by_role("button", name="Al final viene").click()
        manager.locator("dialog").last.get_by_role("button", name="Sí, viene").click()
        expect(manager.get_by_text("Listo, ya no buscamos a nadie.")).to_be_visible()
        assert str(days[1]) not in [lock["locked_date"] for lock in self.api(manager, "GET", f"/employee/{people['Paula Núñez']}/lock") or []]

        # The only other cook is already working: it is noted, and nobody is asked
        away(made[2])
        expect(box.get_by_text("No hay a quién preguntarle")).to_be_visible()
        box.get_by_label("Por enfermedad").check()
        box.get_by_role("button", name="Anotar que no viene").click()
        expect(manager.get_by_text("Quedó anotado. El turno sigue sin cubrir.")).to_be_visible()
        locks = {lock["locked_date"]: (lock["lock_reason"], bool(lock["missed_minutes"])) for lock in self.api(manager, "GET", f"/employee/{people['Marco Rossi']}/lock")}
        assert locks[str(days[0])] == ("sick", True), locks
        # It was a mistake: from the same place
        away(made[2])
        expect(box.get_by_text("Ya está anotado que no viene")).to_be_visible()
        box.get_by_role("button", name="Al final viene").click()
        manager.locator("dialog").last.get_by_role("button", name="Sí, viene").click()
        expect(manager.get_by_text("Listo: el turno sigue siendo de Marco Rossi.")).to_be_visible()
        assert str(days[0]) not in [lock["locked_date"] for lock in self.api(manager, "GET", f"/employee/{people['Marco Rossi']}/lock") or []]

    def neighbour(self, manager, employee, branch, people, shift):
        """Another company at the same time: nothing of the first one can be reached from it."""
        other = self.page("another company")
        self.sign_up(other, "El Puerto", f"otro-{self.stamp}@example.com")
        expect(other.get_by_role("heading", name="Preparemos El Puerto")).to_be_visible()
        version = self.api(manager, "GET", f"/branch/{branch}/schedule/{self.monday}/versions")[0]["id"]
        person = people["Lucía Fernández"]
        for method, path, body in [
            ("GET", f"/branch/{branch}", None), ("GET", f"/branch/{branch}/employees", None), ("GET", f"/branch/{branch}/schedule/{self.monday}", None), ("GET", f"/version/{version}", None),
            ("GET", f"/employee/{person}/export", None), ("GET", f"/shift/{shift['id']}", None), ("PATCH", f"/shift/{shift['id']}", {"is_pinned": True}), ("DELETE", f"/employee/{person}", None),
            ("POST", f"/employee/{person}/invite", {"language": "es"}), ("POST", f"/branch/{branch}/announcements", {"title": "x", "body": "x"}),
        ]:
            self.api(other, method, path, body, status=404)
        assert not self.api(other, "GET", "/employee/") and not self.api(other, "GET", "/branch/")
        for path in (f"/branch/{branch}/employees", f"/employee/{person}", "/audit/", f"/version/{version}"):
            self.api(employee, "GET", path, status=403)
        self.done("Another company, and an employee, cannot reach any of it", other)

        new = f"nuevo-{self.stamp}@example.com"
        self.go(other, "/ajustes?seccion=cuenta")
        change = other.locator("section", has=other.get_by_role("heading", name="Cambiar el correo"))
        change.get_by_label("Correo nuevo").fill(new)
        change.get_by_label("Tu contraseña").fill(PASSWORD)
        change.get_by_role("button", name="Mandar el enlace").click()
        other.goto(self.link("confirmar-email", new))
        other.get_by_label("Tu contraseña").fill("not this one, really")
        other.get_by_role("button", name="Confirmar la dirección").click()
        expect(other.get_by_text("La contraseña actual no es correcta.").first).to_be_visible()
        other.get_by_label("Tu contraseña").fill(PASSWORD)
        other.get_by_role("button", name="Confirmar la dirección").click()
        expect(other.get_by_role("heading", name="Dirección confirmada")).to_be_visible()
        other.get_by_role("link", name="Entrar").click()
        self.sign_in(other, new)
        expect(other.get_by_role("heading", name="Preparemos El Puerto")).to_be_visible()
        self.done("An owner changes the email of the account", other)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", required=True)
    parser.add_argument("--log", required=True, help="the output of the server, in UTF-8")
    parser.add_argument("--browser", choices=("chromium", "firefox", "webkit"), default="chromium")
    parser.add_argument("--channel", help="for example chrome, to use the one that is installed")
    parser.add_argument("--claude", type=int, metavar="PORT", help="where the server looks for the API of Anthropic, to go through the chat too")
    parser.add_argument("--shots", help="a folder for one screenshot of each step")
    options = parser.parse_args()
    with sync_playwright() as play:
        restaurant = Restaurant(getattr(play, options.browser).launch(channel=options.channel), options)
        restaurant.run()
    if restaurant.faults:
        raise SystemExit("Errors in the pages:\n" + "\n".join(restaurant.faults))
    print(f"{len(restaurant.steps)} steps, no errors in the pages")


if __name__ == "__main__":
    main()

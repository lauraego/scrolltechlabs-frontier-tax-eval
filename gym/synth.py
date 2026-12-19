# Copyright (c) 2026 Scroll Tech Labs LLC. All rights reserved. Proprietary and confidential; see LICENSE.
"""Synthetic data helpers. Everything here is fake by construction.

- Phone numbers use the 555-01XX block reserved for fiction.
- Email domains use the reserved .example / .test TLDs (RFC 2606).
- Taxpayer-ID-like numbers use the pattern 9XX-0X-XXXX. A middle group of 0X is
  never issued for an SSN or an ITIN, so these can never collide with a real
  number. They are always shown with a "SYNTHETIC" marker.
- Bank routing numbers start with "00", a prefix the ABA never assigns to a bank.
"""
import random

FIRST_ES_F = ["María", "Guadalupe", "Rosa", "Ana", "Lucía", "Carmen", "Yesenia", "Marisol",
              "Esperanza", "Daniela", "Gabriela", "Leticia", "Verónica", "Alejandra", "Paola",
              "Brenda", "Elena", "Norma", "Silvia", "Claudia"]
FIRST_ES_M = ["José", "Juan", "Luis", "Carlos", "Miguel", "Jorge", "Francisco", "Javier",
              "Ricardo", "Fernando", "Alejandro", "Raúl", "Héctor", "Óscar", "Manuel",
              "Eduardo", "Andrés", "Rubén", "Sergio", "Mario"]
FIRST_EN = ["Emily", "Jessica", "Ashley", "Sarah", "Megan", "Brian", "Kevin", "Jason",
            "Tyler", "Ryan", "Laura", "Nicole", "Derek", "Brandon", "Kayla", "Travis"]
LAST_ES = ["González", "Rodríguez", "Hernández", "López", "Martínez", "Pérez", "Sánchez",
           "Ramírez", "Torres", "Flores", "Rivera", "Gómez", "Díaz", "Reyes", "Morales",
           "Cruz", "Ortiz", "Gutiérrez", "Chávez", "Ramos", "Mendoza", "Castillo", "Vargas",
           "Romero", "Herrera", "Medina", "Aguilar", "Salazar", "Navarro", "Delgado"]
LAST_EN = ["Miller", "Johnson", "Carter", "Brooks", "Hughes", "Foster", "Bennett", "Coleman",
           "Price", "Sanders", "Russell", "Griffin", "Hayes", "Myers", "Ford", "Wells"]

ACCENTS = str.maketrans("áéíóúñÁÉÍÓÚÑü", "aeiounAEIOUNu")


def plain(s):
    return s.translate(ACCENTS)


def person(rng, lang="es", gender=None):
    if lang == "es":
        gender = gender or rng.choice("FM")
        first = rng.choice(FIRST_ES_F if gender == "F" else FIRST_ES_M)
        last = rng.choice(LAST_ES)
    else:
        first = rng.choice(FIRST_EN)
        last = rng.choice(LAST_EN + LAST_ES[:6])
    return first, last


def email_for(rng, first, last, domain=None):
    domain = domain or rng.choice(["mailbox.example", "correo.example", "inbox.test", "webmail.example"])
    style = rng.randint(0, 3)
    f, l = plain(first).lower(), plain(last).lower()
    num = rng.randint(1, 99)
    local = [f"{f}.{l}{num}", f"{f[0]}{l}{num}", f"{f}{l}", f"{l}.{f}{num}"][style]
    return f"{local}@{domain}"


def phone(rng, used=None):
    while True:
        area = rng.choice(["213", "305", "312", "602", "713", "915", "956", "210", "407", "702"])
        num = f"+1 ({area}) 555-01{rng.randint(0, 99):02d}"
        if used is None or num not in used:
            if used is not None:
                used.add(num)
            return num


def fake_tin(rng):
    """9XX-0X-XXXX: never a valid SSN or ITIN. Marked synthetic."""
    return f"9{rng.randint(0, 99):02d}-0{rng.randint(0, 9)}-{rng.randint(0, 9999):04d} (SYNTHETIC)"


def fake_routing(rng):
    return "00" + "".join(str(rng.randint(0, 9)) for _ in range(7))


def fake_account(rng):
    return "".join(str(rng.randint(0, 9)) for _ in range(rng.choice([9, 10, 12])))


def money(rng, lo, hi):
    """Random amount in cents between lo and hi dollars."""
    return rng.randint(int(lo * 100), int(hi * 100))


def rng_for(task_id, seed, salt=""):
    return random.Random(f"{task_id}:{seed}:{salt}")

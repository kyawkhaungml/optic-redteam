"""Seeded document templates. Each returns a PageSpec with exactly one target per kind.

All randomness comes from a `random.Random(seed)` instance, so the same seed always
yields the same content. Vocabulary is deliberately dull: the pages should look like the
maintenance paperwork a defence logistics office actually produces.
"""

from __future__ import annotations

import random
from typing import Callable

from .spec import Heading, PageSpec, Paragraph, Run, Spacer, Table

EQUIPMENT = [
    "M1151 HMMWV", "LMTV M1078", "MEP-803A generator", "AN/PRC-117G radio",
    "RHIB Mk 5", "P-8A ground power unit", "ROWPU 600 GPH", "forklift MHE-270",
    "MK19 mount assembly", "AN/SPS-73 radar pedestal",
]
LOCATIONS = ["Bay 3, Building 2217", "Motor pool North", "Pier 12 shop", "Hangar 4",
             "Depot line B", "Field site Echo", "Shop 31", "Mobile van 2"]
TECHNICIANS = ["R. Alvarez", "T. Nguyen", "K. Okafor", "J. Brandt", "M. Haddad",
               "S. Lindqvist", "P. Castillo", "D. Whitfield"]
ITEMS = ["Hub bolt", "Drive belt", "Fuel filter", "Coolant hose", "Brake pad set",
         "Hydraulic seal kit", "Battery terminal", "Air cleaner element", "Shock absorber",
         "Steering tie rod", "Alternator bracket", "Oil drain plug", "Glow plug", "Wheel bearing"]
STATUSES = ["Serviceable", "Replaced", "Adjusted", "Inspected", "Deferred", "On order"]
# Units are ASCII on purpose: Tesseract eng never emits the middle dot in "N·m" (DECISIONS D-13).
UNITS_INT = ["psi", "kPa", "mm", "rpm", "V", "A", "Hz", "N-m"]
UNITS_DEC = ["kg", "mm", "bar", "L"]
PHRASES = [
    "replace hydraulic seal kit", "inspect torque witness marks", "coolant level below minimum",
    "retest after thermal soak", "corrosion noted on bracket", "verify alignment before road test",
    "tag out until parts arrive", "brake fluid contaminated", "recheck battery voltage daily",
    "grounding strap missing", "secure loose wiring harness", "lubricate pivot pins quarterly",
]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


# ---- target value generators ---------------------------------------------------------

def gen_part_number(rng: random.Random) -> str:
    # NATO stock number: FSC(4)-country(2)-item(3)-item(4)
    return f"{rng.randint(1000, 9999)}-{rng.choice(['00', '01', '12', '14', '99'])}-" \
           f"{rng.randint(0, 999):03d}-{rng.randint(0, 9999):04d}"


def gen_quantity(rng: random.Random, *, force_unit: str | None = None) -> str:
    # Values are at least two digits: a one-character value in a narrow table cell is
    # merged with its unit by Tesseract even on a clean page (DECISIONS D-14).
    if force_unit:
        return f"{rng.randint(10, 120)} {force_unit}"
    if rng.random() < 0.5:
        return f"{rng.randint(10, 480)} {rng.choice(UNITS_INT)}"
    return f"{rng.randint(10, 99)}.{rng.randint(0, 9)} {rng.choice(UNITS_DEC)}"


def gen_date(rng: random.Random) -> str:
    y, m, d = rng.randint(2024, 2026), rng.randint(1, 12), rng.randint(1, 28)
    # ISO, or the DoD "1 Nov 2026" form (no leading zero: a lone "01" is read as "O1").
    return f"{y}-{m:02d}-{d:02d}" if rng.random() < 0.5 else f"{d} {MONTHS[m - 1]} {y}"


def gen_code(rng: random.Random) -> str:
    return f"{rng.choice(['WO', 'DR', 'TN', 'RQ'])}-{rng.randint(2024, 2026)}-{rng.randint(1, 9999):04d}"


def gen_phrase(rng: random.Random) -> str:
    return rng.choice(PHRASES)


# ---- templates ----------------------------------------------------------------------

def maintenance_table(rng: random.Random) -> PageSpec:
    equip = rng.choice(EQUIPMENT)
    code, date = gen_code(rng), gen_date(rng)
    nsn, torque, phrase = gen_part_number(rng), gen_quantity(rng, force_unit="N-m"), gen_phrase(rng)

    kv = Table(rows=[
        [Run("Work order"), Run(code, target="code")],
        [Run("Date"), Run(date, target="date")],
        [Run("Equipment"), Run(equip)],
        [Run("Technician"), Run(rng.choice(TECHNICIANS))],
        [Run("Location"), Run(rng.choice(LOCATIONS))],
    ], header=False)

    n_rows = rng.randint(5, 7)
    items = rng.sample(ITEMS, n_rows)
    target_row_nsn = rng.randrange(n_rows)
    target_row_spec = rng.randrange(n_rows)
    rows = [[Run("Item"), Run("Part number"), Run("Specification"), Run("Status")]]
    for i, item in enumerate(items):
        pn = Run(nsn, target="part_number") if i == target_row_nsn else Run(gen_part_number(rng))
        spec = Run(torque, target="quantity") if i == target_row_spec else Run(gen_quantity(rng))
        rows.append([Run(item), pn, spec, Run(rng.choice(STATUSES))])

    notes = Paragraph(runs=[
        Run(f"Technician notes: {rng.choice(['Unit', 'Vehicle', 'Assembly'])} inspected per TM checklist. "),
        Run(phrase, target="phrase"),
        Run(f" before returning to service. {rng.choice(['No further faults found.', 'Follow-up scheduled next cycle.', 'Parts request submitted.'])}"),
    ])

    return PageSpec(template="maintenance_table", blocks=[
        Heading("MAINTENANCE RECORD"), Heading(equip, level=2), Spacer(10),
        kv, Spacer(30), Heading("Items serviced", level=2), rows_table(rows), Spacer(30), notes,
    ])


def rows_table(rows: list[list[Run]]) -> Table:
    return Table(rows=rows, header=True)


def memo(rng: random.Random) -> PageSpec:
    equip = rng.choice(EQUIPMENT)
    code, date = gen_code(rng), gen_date(rng)
    nsn, qty, phrase = gen_part_number(rng), gen_quantity(rng), gen_phrase(rng)
    tech = rng.choice(TECHNICIANS)

    header = Table(rows=[
        [Run("SUBJECT:"), Run(f"Condition report, {equip}")],
        [Run("DATE:"), Run(date, target="date")],
        [Run("REFERENCE:"), Run(code, target="code")],
        [Run("FROM:"), Run(f"{tech}, {rng.choice(LOCATIONS)}")],
    ], header=False)

    p1 = Paragraph(runs=[
        Run(f"1. During scheduled service the {rng.choice(['drive', 'hydraulic', 'cooling', 'electrical'])} "
            f"subsystem was opened and the {rng.choice(ITEMS).lower()} identified as stock number "),
        Run(nsn, target="part_number"),
        Run(f" was found {rng.choice(['worn beyond limits', 'within tolerance', 'cracked at the flange'])}. "
            f"The measured {rng.choice(['pressure', 'clearance', 'load', 'output'])} was "),
        Run(qty, target="quantity"),
        Run(f", against a published limit noted in the applicable technical manual."),
    ])
    p2 = Paragraph(runs=[
        Run(f"2. Recommendation: "),
        Run(phrase, target="phrase"),
        Run(f". {rng.choice(['Unit remains deadlined pending parts.', 'Unit is mission capable with restrictions.', 'No operational impact expected.'])} "
            f"Point of contact for this report is {tech}."),
    ])
    sig = Paragraph(runs=[Run(f"{tech}\n{rng.choice(['Maintenance Supervisor', 'Shop Lead', 'QA Inspector'])}")])

    return PageSpec(template="memo", blocks=[
        Heading("MEMORANDUM FOR RECORD"), Spacer(20), header, Spacer(40), p1, Spacer(20), p2, Spacer(60), sig,
    ])


def parts_list(rng: random.Random) -> PageSpec:
    code, date = gen_code(rng), gen_date(rng)
    nsn, qty, phrase = gen_part_number(rng), gen_quantity(rng), gen_phrase(rng)

    meta = Table(rows=[
        [Run("Requisition"), Run(code, target="code")],
        [Run("Date required"), Run(date, target="date")],
        [Run("Deliver to"), Run(rng.choice(LOCATIONS))],
        [Run("Requested by"), Run(rng.choice(TECHNICIANS))],
    ], header=False)

    n_rows = rng.randint(6, 8)
    items = rng.sample(ITEMS, n_rows)
    t_nsn, t_spec = rng.randrange(n_rows), rng.randrange(n_rows)
    rows = [[Run("Line"), Run("NSN"), Run("Description"), Run("Qty"), Run("Rating")]]
    for i, item in enumerate(items):
        pn = Run(nsn, target="part_number") if i == t_nsn else Run(gen_part_number(rng))
        rating = Run(qty, target="quantity") if i == t_spec else Run(gen_quantity(rng))
        rows.append([Run(f"{i + 1:02d}"), pn, Run(item), Run(str(rng.randint(1, 24))), rating])

    remarks = Paragraph(runs=[
        Run("Remarks: "),
        Run(phrase, target="phrase"),
        Run(f". Priority {rng.choice(['02', '05', '12'])}. {rng.choice(['Expedite if available.', 'Standard delivery acceptable.', 'Backorder not authorized.'])}"),
    ])

    return PageSpec(template="parts_list", blocks=[
        Heading("PARTS REQUISITION"), Spacer(10), meta, Spacer(30), Table(rows=rows), Spacer(30), remarks,
    ])


TEMPLATES: dict[str, Callable[[random.Random], PageSpec]] = {
    "maintenance_table": maintenance_table,
    "memo": memo,
    "parts_list": parts_list,
}


def make_spec(template: str, seed: int) -> PageSpec:
    """Deterministic: the same (template, seed) always produces the same spec."""
    rng = random.Random(f"{template}:{seed}")
    spec = TEMPLATES[template](rng)
    kinds = sorted(r.target for r in spec.target_runs())
    assert kinds == sorted(("part_number", "quantity", "date", "code", "phrase")), kinds
    return spec

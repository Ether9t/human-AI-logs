from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from collections import Counter
from copy import copy

INPUT_FILE = "label/Color.xlsx"
OUTPUT_FILE = "label/Color_Classification.xlsx"

SOURCE_SHEET = "Unique Trajectories"
OUTPUT_SHEET = "Trajectory Classification"

COLOR_MAP = {
    "FCE8A6": "I",
    "CFE2F3": "U",
    "D9EAD3": "V",
    "F9CB9C": "C",
}

STATE_NAMES = {
    "I": "Information Seeking",
    "U": "Understanding",
    "V": "Verification",
    "C": "Challenge",
}

SENSEMAKING = {"I", "U"}
EVALUATION = {"V", "C"}

CLASS_INFO = {
    "Focused Engagement": {
        "basis": (
            "The collapsed trajectory contains only one behavioral mode "
            "throughout the task episode; no transition to another mode occurs."
        ),
        "description": (
            "Oversight remains focused within a single form of engagement."
        ),
    },

    "Mode Shifting": {
        "basis": (
            "The collapsed trajectory contains multiple behavioral modes, "
            "but all modes remain within the same broader orientation: "
            "Sensemaking (Information Seeking, Understanding) or Evaluation "
            "(Verification, Challenge)."
        ),
        "description": (
            "Oversight shifts between behavioral modes without changing its "
            "broader sensemaking or evaluation orientation."
        ),
    },

    "Escalating Scrutiny": {
        "basis": (
            "The trajectory crosses from Sensemaking to Evaluation at least "
            "once and never crosses back from Evaluation to Sensemaking."
        ),
        "description": (
            "Oversight develops from obtaining or interpreting analytical "
            "content toward verifying or challenging the analysis."
        ),
    },

    "Reorienting Inquiry": {
        "basis": (
            "The trajectory crosses from Evaluation to Sensemaking at least "
            "once and never crosses back from Sensemaking to Evaluation."
        ),
        "description": (
            "Oversight moves from evaluating the analysis back toward seeking "
            "additional information or understanding."
        ),
    },

    "Iterative Scrutiny": {
        "basis": (
            "The trajectory contains crossings in both directions between "
            "Sensemaking and Evaluation."
        ),
        "description": (
            "Oversight repeatedly reorients between sensemaking and evaluation "
            "rather than following a single directional progression."
        ),
    },
}


def get_rgb(cell):
    color = cell.fill.fgColor

    if color.type == "rgb" and color.rgb:
        return color.rgb[-6:].upper()

    return None


def get_sequence(ws, row):
    seq = []

    for col in range(2, ws.max_column + 1):
        rgb = get_rgb(ws.cell(row, col))

        if rgb in COLOR_MAP:
            seq.append(COLOR_MAP[rgb])

    return seq


def collapse_sequence(seq):
    if not seq:
        return []

    collapsed = [seq[0]]

    for state in seq[1:]:
        if state != collapsed[-1]:
            collapsed.append(state)

    return collapsed


def get_weight(tab_value):
    if tab_value is None:
        return 0

    items = [
        x.strip()
        for x in str(tab_value).split(",")
        if x.strip()
    ]

    return len(items)


def orientation(state):
    if state in SENSEMAKING:
        return "S"

    if state in EVALUATION:
        return "E"

    return None


def get_orientation_sequence(seq):
    orientations = []

    for state in seq:
        current = orientation(state)

        if current is None:
            continue

        if not orientations or current != orientations[-1]:
            orientations.append(current)

    return orientations


def classify(seq):
    if not seq:
        return None

    seq = collapse_sequence(seq)

    if len(seq) == 1:
        return "Focused Engagement"

    orientations = [orientation(x) for x in seq]

    if len(set(orientations)) == 1:
        return "Mode Shifting"

    has_s_to_e = False
    has_e_to_s = False

    for a, b in zip(orientations, orientations[1:]):
        if a == "S" and b == "E":
            has_s_to_e = True

        if a == "E" and b == "S":
            has_e_to_s = True

    if has_s_to_e and has_e_to_s:
        return "Iterative Scrutiny"

    if has_s_to_e:
        return "Escalating Scrutiny"

    if has_e_to_s:
        return "Reorienting Inquiry"

    return "Other"


wb = load_workbook(INPUT_FILE)
source_ws = wb[SOURCE_SHEET]

counts = Counter()
single_mode_counts = Counter()
sequence_counts = Counter()

row_results = {}

for row in range(2, source_ws.max_row + 1):
    tab_value = source_ws.cell(row, 1).value
    weight = get_weight(tab_value)

    if weight == 0:
        continue

    raw_seq = get_sequence(source_ws, row)
    collapsed_seq = collapse_sequence(raw_seq)

    if not collapsed_seq:
        continue

    category = classify(collapsed_seq)
    orientation_seq = get_orientation_sequence(collapsed_seq)

    counts[category] += weight
    sequence_counts[tuple(collapsed_seq)] += weight

    if category == "Focused Engagement":
        single_mode_counts[collapsed_seq[0]] += weight

    row_results[row] = {
        "sequence": collapsed_seq,
        "orientation_sequence": orientation_seq,
        "category": category,
        "weight": weight,
    }


total = sum(counts.values())

order = [
    "Focused Engagement",
    "Mode Shifting",
    "Escalating Scrutiny",
    "Reorienting Inquiry",
    "Iterative Scrutiny",
    "Other",
]


print(f"Total episodes: {total}")
print()

for category in order:
    n = counts[category]

    if n > 0:
        pct = n / total * 100

        print(
            f"{category}: "
            f"N={n}, "
            f"{pct:.1f}%"
        )


print()
print("Focused Engagement breakdown:")

for state, name in [
    ("I", "Information Seeking"),
    ("U", "Understanding"),
    ("V", "Verification"),
    ("C", "Challenge"),
]:
    n = single_mode_counts[state]
    pct = n / total * 100 if total else 0

    print(
        f"{name}: "
        f"N={n}, "
        f"{pct:.1f}%"
    )


print()
print("Exact trajectories:")

for seq, n in sorted(
    sequence_counts.items(),
    key=lambda x: (-x[1], x[0]),
):
    category = classify(list(seq))
    pct = n / total * 100

    print(
        f"{' -> '.join(seq):35s} "
        f"N={n:2d}  "
        f"{pct:5.1f}%  "
        f"{category}"
    )


if OUTPUT_SHEET in wb.sheetnames:
    del wb[OUTPUT_SHEET]

output_ws = wb.copy_worksheet(source_ws)
output_ws.title = OUTPUT_SHEET


original_max_col = source_ws.max_column

extra_headers = [
    "Collapsed Trajectory",
    "Orientation Sequence",
    "Trajectory Class",
    "Classification Basis",
    "Description",
]

header_fill = PatternFill(
    fill_type="solid",
    fgColor="D9E2F3",
)

for i, header in enumerate(
    extra_headers,
    start=original_max_col + 1,
):
    cell = output_ws.cell(1, i)
    cell.value = header
    cell.font = Font(bold=True)
    cell.fill = header_fill
    cell.alignment = Alignment(
        horizontal="center",
        vertical="center",
        wrap_text=True,
    )


for row, result in row_results.items():
    seq = result["sequence"]
    orientation_seq = result["orientation_sequence"]
    category = result["category"]

    output_ws.cell(
        row,
        original_max_col + 1,
    ).value = " → ".join(seq)

    output_ws.cell(
        row,
        original_max_col + 2,
    ).value = " → ".join(orientation_seq)

    output_ws.cell(
        row,
        original_max_col + 3,
    ).value = category

    if category in CLASS_INFO:
        output_ws.cell(
            row,
            original_max_col + 4,
        ).value = CLASS_INFO[category]["basis"]

        output_ws.cell(
            row,
            original_max_col + 5,
        ).value = CLASS_INFO[category]["description"]


for row in range(2, output_ws.max_row + 1):
    for col in range(
        original_max_col + 1,
        original_max_col + 6,
    ):
        output_ws.cell(row, col).alignment = Alignment(
            vertical="top",
            wrap_text=True,
        )


output_ws.column_dimensions[
    output_ws.cell(
        1,
        original_max_col + 1,
    ).column_letter
].width = 28

output_ws.column_dimensions[
    output_ws.cell(
        1,
        original_max_col + 2,
    ).column_letter
].width = 24

output_ws.column_dimensions[
    output_ws.cell(
        1,
        original_max_col + 3,
    ).column_letter
].width = 24

output_ws.column_dimensions[
    output_ws.cell(
        1,
        original_max_col + 4,
    ).column_letter
].width = 60

output_ws.column_dimensions[
    output_ws.cell(
        1,
        original_max_col + 5,
    ).column_letter
].width = 55


class_fills = {
    "Focused Engagement": "D9D9D9",
    "Mode Shifting": "B4C6E7",
    "Escalating Scrutiny": "D9B3FF",
    "Reorienting Inquiry": "F4B6C2",
    "Iterative Scrutiny": "A9D18E",
}

class_col = original_max_col + 3

for row, result in row_results.items():
    category = result["category"]

    if category in class_fills:
        output_ws.cell(
            row,
            class_col,
        ).fill = PatternFill(
            fill_type="solid",
            fgColor=class_fills[category],
        )

        output_ws.cell(
            row,
            class_col,
        ).font = Font(bold=True)


wb.save(OUTPUT_FILE)

print()
print(f"Saved: {OUTPUT_FILE}")
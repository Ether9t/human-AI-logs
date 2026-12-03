import re
import math
from copy import copy
from collections import Counter
from xml.etree import ElementTree as ET
from openpyxl import load_workbook, Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

INPUT_FILE  = "label/participants/participant_chat.xlsx"
OUTPUT_FILE = "label/color_classification.xlsx"

OPEN_CODE_COLUMN = "Open Code"
SKIP_TABS        = {"example", "summary", "color"}

CATEGORY_MAP = {
    "requesting direct answer":         "YELLOW",
    "requesting information":           "YELLOW",
    "requesting clarification":         "BLUE",
    "requesting justification":         "BLUE",
    "challenging the agent":            "ORANGE",
    "proposing an alternative":         "ORANGE",
    "requesting re-analysis":           "GREEN",
    "requesting result verification":   "GREEN",
    "requesting data validation":       "GREEN",
    "requesting assumption validation": "GREEN",
}

OUTPUT_FILLS = {
    "YELLOW": PatternFill("solid", fgColor="FCE8A6"),
    "BLUE":   PatternFill("solid", fgColor="CFE2F3"),
    "ORANGE": PatternFill("solid", fgColor="F9CB9C"),
    "GREEN":  PatternFill("solid", fgColor="D9EAD3"),
}

COLOR_TO_STATE = {
    "FCE8A6": "I",
    "CFE2F3": "U",
    "D9EAD3": "V",
    "F9CB9C": "C",
}

CATEGORY_TO_STATE = {
    "YELLOW": "I",
    "BLUE":   "U",
    "GREEN":  "V",
    "ORANGE": "C",
}

STATE_FULL = {
    "I": "Information Seeking",
    "U": "Understanding",
    "V": "Verification",
    "C": "Challenge",
}

CLASS_FILLS = {
    "Focused Engagement":  "FCE8A6",
    "Mode Shifting":       "CFE2F3",
    "Escalating Scrutiny": "D9EAD3",
    "Reorienting Inquiry": "F9CB9C",
    "Iterative Scrutiny":  "F6B26B",
}

CLASS_INFO = {
    "Focused Engagement": {
        "basis": (
            "The collapsed trajectory contains only one behavioral mode "
            "throughout the task episode; no transition to another mode occurs."
        ),
        "description": "Oversight remains focused within a single form of engagement.",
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

GROUPS = {
    "A1": {
        1: ("Steam",   1, "Reference"),
        2: ("Steam",   2, "Flawed"),
        3: ("Instacart", 3, "Reference"),
        4: ("Instacart", 4, "Flawed"),
    },
    "A2": {
        1: ("Steam",   1, "Flawed"),
        2: ("Steam",   2, "Reference"),
        3: ("Instacart", 3, "Flawed"),
        4: ("Instacart", 4, "Reference"),
    },
    "B1": {
        1: ("Instacart", 1, "Reference"),
        2: ("Instacart", 2, "Flawed"),
        3: ("Steam",   3, "Reference"),
        4: ("Steam",   4, "Flawed"),
    },
    "B2": {
        1: ("Instacart", 1, "Flawed"),
        2: ("Instacart", 2, "Reference"),
        3: ("Steam",   3, "Flawed"),
        4: ("Steam",   4, "Reference"),
    },
    "C1": {
        1: ("Steam",   3, "Reference"),
        2: ("Steam",   4, "Flawed"),
        3: ("Instacart", 1, "Reference"),
        4: ("Instacart", 2, "Flawed"),
    },
    "C2": {
        1: ("Steam",   3, "Flawed"),
        2: ("Steam",   4, "Reference"),
        3: ("Instacart", 1, "Flawed"),
        4: ("Instacart", 2, "Reference"),
    },
    "D1": {
        1: ("Instacart", 3, "Reference"),
        2: ("Instacart", 4, "Flawed"),
        3: ("Steam",   1, "Reference"),
        4: ("Steam",   2, "Flawed"),
    },
    "D2": {
        1: ("Instacart", 3, "Flawed"),
        2: ("Instacart", 4, "Reference"),
        3: ("Steam",   1, "Flawed"),
        4: ("Steam",   2, "Reference"),
    },
}

TASK_COLORS = {
    1: (251, 242, 208),
    2: (221, 233, 213),
    3: (206, 218, 245),
    4: (245, 230, 208),
}

HEADER_FILL = PatternFill("solid", fgColor="D9E1F2")
THIN_GRAY   = Side(style="thin", color="D9D9D9")
CELL_BORDER = Border(
    left=THIN_GRAY, right=THIN_GRAY,
    top=THIN_GRAY,  bottom=THIN_GRAY,
)

SENSEMAKING = {"I", "U"}
EVALUATION  = {"V", "C"}

CLASS_ORDER = [
    "Focused Engagement",
    "Mode Shifting",
    "Escalating Scrutiny",
    "Reorienting Inquiry",
    "Iterative Scrutiny",
    "Other",
]


def style_header(cell, value):
    cell.value     = value
    cell.font      = Font(bold=True)
    cell.fill      = copy(HEADER_FILL)
    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    cell.border    = copy(CELL_BORDER)


def normalize_text(value):
    if value is None:
        return ""
    text = str(value).strip().lower()
    text = text.replace("\u2013", "-").replace("\u2014", "-")
    text = re.sub(r"\s+", " ", text)
    return text


def parse_tab_name(name):
    m = re.fullmatch(
        r"P(\d+)(A1|A2|B1|B2|C1|C2|D1|D2)",
        name.strip(),
        re.IGNORECASE,
    )
    if not m:
        return None
    return int(m.group(1)), m.group(2).upper()


def rgb_distance(a, b):
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def apply_tint(rgb, tint):
    if not tint:
        return rgb
    result = []
    for v in rgb:
        nv = v * (1 + tint) if tint < 0 else v * (1 - tint) + 255 * tint
        result.append(max(0, min(255, round(nv))))
    return tuple(result)


def parse_theme_colors(wb):
    if not wb.loaded_theme:
        return {}
    root   = ET.fromstring(wb.loaded_theme)
    ns     = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
    scheme = root.find(".//a:clrScheme", ns)
    if scheme is None:
        return {}
    theme_colors = {}
    for index, child in enumerate(list(scheme)):
        color_child = list(child)[0] if len(child) else None
        if color_child is None:
            continue
        tag = color_child.tag.split("}")[-1]
        val = (
            color_child.attrib.get("val") if tag == "srgbClr"
            else color_child.attrib.get("lastClr") if tag == "sysClr"
            else None
        )
        if val and len(val) == 6:
            theme_colors[index] = tuple(int(val[i:i+2], 16) for i in (0, 2, 4))
    return theme_colors


def cell_rgb(cell, theme_colors):
    fill = cell.fill
    if fill is None:
        return None
    color = fill.fgColor
    if color is None:
        return None
    if color.type == "rgb" and color.rgb:
        val = color.rgb[-6:]
        try:
            return tuple(int(val[i:i+2], 16) for i in (0, 2, 4))
        except Exception:
            return None
    if color.type == "theme" and color.theme is not None:
        base = theme_colors.get(color.theme)
        if base:
            return apply_tint(base, color.tint or 0)
    return None


def task_position_from_rgb(rgb):
    if rgb is None:
        return None
    distances = {p: rgb_distance(rgb, t) for p, t in TASK_COLORS.items()}
    best = min(distances, key=distances.get)
    return best if distances[best] <= 45 else None


def get_first_open_code(value):
    if value is None:
        return ""
    text = str(value).strip()
    if not text:
        return ""
    positions = [text.find(s) for s in ["\n", ";", "|", ","] if text.find(s) != -1]
    if positions:
        text = text[:min(positions)]
    return text.strip()


def map_open_code_to_category(open_code):
    return CATEGORY_MAP.get(normalize_text(open_code))


def find_header_row(ws):
    target = normalize_text(OPEN_CODE_COLUMN)
    for row in ws.iter_rows():
        for cell in row:
            if normalize_text(cell.value) == target:
                return cell.row, cell.column
    return None, None


def process_sheet(ws, group, theme_colors):
    header_row, open_code_col = find_header_row(ws)
    if header_row is None:
        return []

    headers = [c.value for c in ws[1]]
    try:
        action_col_idx = headers.index("Action") + 1
    except ValueError:
        return []

    task_sequences = {1: [], 2: [], 3: [], 4: []}
    detected_positions = set()

    for row_num in range(header_row + 1, ws.max_row + 1):
        open_code_value = ws.cell(row=row_num, column=open_code_col).value
        if open_code_value is None:
            continue

        first_open_code = get_first_open_code(open_code_value)
        if not first_open_code:
            continue

        category = map_open_code_to_category(first_open_code)

        rgb      = cell_rgb(ws.cell(row_num, action_col_idx), theme_colors)
        position = task_position_from_rgb(rgb)

        if position is None:
            continue

        detected_positions.add(position)

        if category is not None:
            task_sequences[position].append(category)

    tasks = []
    for position in range(1, 5):
        if position not in detected_positions:
            continue
        _, _, condition = GROUPS[group][position]
        tasks.append({
            "tab":       ws.title,
            "position":  position,
            "condition": condition,
            "steps":     task_sequences[position],
        })

    return tasks


def collapse_sequence(seq):
    if not seq:
        return []
    collapsed = [seq[0]]
    for s in seq[1:]:
        if s != collapsed[-1]:
            collapsed.append(s)
    return collapsed


def orientation(state):
    if state in SENSEMAKING:
        return "S"
    if state in EVALUATION:
        return "E"
    return None


def get_orientation_sequence(seq):
    result = []
    for s in seq:
        o = orientation(s)
        if o and (not result or o != result[-1]):
            result.append(o)
    return result


def classify(seq):
    if not seq:
        return None
    seq = collapse_sequence(seq)
    if len(seq) == 1:
        return "Focused Engagement"
    orientations = [orientation(x) for x in seq]
    if len(set(orientations)) == 1:
        return "Mode Shifting"
    has_s_to_e = any(a == "S" and b == "E" for a, b in zip(orientations, orientations[1:]))
    has_e_to_s = any(a == "E" and b == "S" for a, b in zip(orientations, orientations[1:]))
    if has_s_to_e and has_e_to_s:
        return "Iterative Scrutiny"
    if has_s_to_e:
        return "Escalating Scrutiny"
    if has_e_to_s:
        return "Reorienting Inquiry"
    return "Other"


def build_trajectories_ws(wb_out, all_tasks):
    ws        = wb_out.create_sheet("Trajectories")
    max_steps = max((len(t["steps"]) for t in all_tasks), default=0)

    style_header(ws.cell(1, 1), "Tab")
    for s in range(1, max_steps + 1):
        style_header(ws.cell(1, s + 1), f"Step {s}")

    for out_row, task in enumerate(all_tasks, start=2):
        c        = ws.cell(out_row, 1, value=task["tab"])
        c.border = copy(CELL_BORDER)
        for step_idx, cat in enumerate(task["steps"], start=2):
            cell        = ws.cell(out_row, step_idx)
            cell.fill   = copy(OUTPUT_FILLS[cat])
            cell.border = copy(CELL_BORDER)

    ws.column_dimensions["A"].width = 22
    for col in range(2, max_steps + 2):
        ws.column_dimensions[get_column_letter(col)].width = 10
    for row in range(2, ws.max_row + 1):
        ws.row_dimensions[row].height = 24
    ws.freeze_panes = "B2"
    return ws


def build_merged_ws(wb_out, source_ws):
    merged_ws        = wb_out.create_sheet("Merged Trajectories")
    all_merged_rows  = []
    max_merged_steps = 0

    for row_num in range(2, source_ws.max_row + 1):
        tab_name       = source_ws.cell(row_num, 1).value
        merged_colors  = []
        previous_color = None
        for col_num in range(2, source_ws.max_column + 1):
            cell = source_ws.cell(row_num, col_num)
            if cell.fill is None or cell.fill.fill_type is None:
                continue
            fg = cell.fill.fgColor
            if fg.type == "rgb":
                sig = ("rgb", fg.rgb)
            elif fg.type == "theme":
                sig = ("theme", fg.theme, fg.tint)
            elif fg.type == "indexed":
                sig = ("indexed", fg.indexed)
            else:
                sig = (fg.type, fg.value)
            if sig != previous_color:
                merged_colors.append(copy(cell.fill))
                previous_color = sig
        all_merged_rows.append((tab_name, merged_colors))
        max_merged_steps = max(max_merged_steps, len(merged_colors))

    style_header(merged_ws.cell(1, 1), "Tab")
    for s in range(1, max_merged_steps + 1):
        style_header(merged_ws.cell(1, s + 1), f"Step {s}")

    for out_row, (tab_name, merged_colors) in enumerate(all_merged_rows, start=2):
        c        = merged_ws.cell(out_row, 1, value=tab_name)
        c.border = copy(CELL_BORDER)
        for step_idx, fill in enumerate(merged_colors, start=2):
            cell        = merged_ws.cell(out_row, step_idx)
            cell.fill   = copy(fill)
            cell.border = copy(CELL_BORDER)

    merged_ws.column_dimensions["A"].width = 22
    for col in range(2, max_merged_steps + 2):
        merged_ws.column_dimensions[get_column_letter(col)].width = 10
    for row in range(2, merged_ws.max_row + 1):
        merged_ws.row_dimensions[row].height = 24
    merged_ws.freeze_panes = "B2"
    return merged_ws


def build_unique_merged_ws(wb_out, merged_ws, all_tasks):
    unique_ws = wb_out.create_sheet("Unique Trajectories")

    task_lookup = {}
    for task in all_tasks:
        task_lookup[(task["tab"], task["position"])] = task

    grouped = {}

    for row_num in range(2, merged_ws.max_row + 1):
        tab_name = merged_ws.cell(row_num, 1).value
        sequence = []
        for col_num in range(2, merged_ws.max_column + 1):
            cell = merged_ws.cell(row_num, col_num)
            if cell.fill is None or cell.fill.fill_type is None:
                continue
            fg = cell.fill.fgColor
            if fg.type == "rgb":
                sig = ("rgb", str(fg.rgb).upper())
            elif fg.type == "theme":
                sig = ("theme", fg.theme, round(float(fg.tint or 0), 6))
            elif fg.type == "indexed":
                sig = ("indexed", fg.indexed)
            else:
                sig = (str(fg.type), str(fg.value))
            sequence.append((sig, copy(cell.fill)))
        if not sequence:
            continue
        key = tuple(item[0] for item in sequence)

        task_index = row_num - 2
        condition  = all_tasks[task_index]["condition"] if task_index < len(all_tasks) else None

        if key not in grouped:
            grouped[key] = {
                "tabs":       [],
                "fills":      [copy(item[1]) for item in sequence],
                "conditions": [],
            }
        grouped[key]["tabs"].append(str(tab_name))
        grouped[key]["conditions"].append(condition)

    max_steps = max((len(v["fills"]) for v in grouped.values()), default=0)
    style_header(unique_ws.cell(1, 1), "Tab")
    for s in range(1, max_steps + 1):
        style_header(unique_ws.cell(1, s + 1), f"Step {s}")

    for out_row, item in enumerate(grouped.values(), start=2):
        c           = unique_ws.cell(out_row, 1, value=", ".join(item["tabs"]))
        c.border    = copy(CELL_BORDER)
        c.alignment = Alignment(vertical="center", wrap_text=True)
        for step_idx, fill in enumerate(item["fills"], start=2):
            cell        = unique_ws.cell(out_row, step_idx)
            cell.fill   = copy(fill)
            cell.border = copy(CELL_BORDER)

    unique_ws.column_dimensions["A"].width = 35
    for col in range(2, max_steps + 2):
        unique_ws.column_dimensions[get_column_letter(col)].width = 10
    for row in range(2, unique_ws.max_row + 1):
        unique_ws.row_dimensions[row].height = 30
    unique_ws.freeze_panes = "B2"
    return unique_ws, grouped


def build_classification_ws(wb_out, unique_ws, grouped):
    class_ws = wb_out.create_sheet("Trajectory Classification")

    for row in unique_ws.iter_rows():
        for cell in row:
            dst = class_ws.cell(row=cell.row, column=cell.column)
            dst.value = cell.value
            if cell.has_style:
                dst.font      = copy(cell.font)
                dst.fill      = copy(cell.fill)
                dst.border    = copy(cell.border)
                dst.alignment = copy(cell.alignment)
    for col_letter, dim in unique_ws.column_dimensions.items():
        class_ws.column_dimensions[col_letter].width = dim.width
    for row_num, dim in unique_ws.row_dimensions.items():
        class_ws.row_dimensions[row_num].height = dim.height
    class_ws.freeze_panes = unique_ws.freeze_panes

    original_max  = unique_ws.max_column
    extra_headers = [
        "Collapsed Trajectory",
        "Orientation Sequence",
        "Trajectory Class",
        "Classification Basis",
        "Description",
    ]
    for i, header in enumerate(extra_headers, start=original_max + 1):
        style_header(class_ws.cell(1, i), header)

    class_col    = original_max + 3
    grouped_list = list(grouped.values())

    for out_row, item in enumerate(grouped_list, start=2):
        if not item["conditions"]:
            continue

        raw_seq = []
        for col in range(2, unique_ws.max_column + 1):
            cell = unique_ws.cell(out_row, col)
            fg   = cell.fill.fgColor if cell.fill else None
            if fg and fg.type == "rgb" and fg.rgb:
                rgb = fg.rgb[-6:].upper()
                if rgb in COLOR_TO_STATE:
                    raw_seq.append(COLOR_TO_STATE[rgb])

        collapsed_seq = collapse_sequence(raw_seq)
        if not collapsed_seq:
            continue

        category        = classify(collapsed_seq)
        orientation_seq = get_orientation_sequence(collapsed_seq)

        class_ws.cell(out_row, original_max + 1).value = " \u2192 ".join(collapsed_seq)
        class_ws.cell(out_row, original_max + 2).value = " \u2192 ".join(orientation_seq)
        class_ws.cell(out_row, original_max + 3).value = category

        if category in CLASS_INFO:
            class_ws.cell(out_row, original_max + 4).value = CLASS_INFO[category]["basis"]
            class_ws.cell(out_row, original_max + 5).value = CLASS_INFO[category]["description"]

        if category in CLASS_FILLS:
            class_ws.cell(out_row, class_col).fill = PatternFill(
                fill_type="solid", fgColor=CLASS_FILLS[category]
            )
            class_ws.cell(out_row, class_col).font = Font(bold=True)

    for row in range(2, class_ws.max_row + 1):
        for col in range(original_max + 1, original_max + 6):
            class_ws.cell(row, col).alignment = Alignment(vertical="top", wrap_text=True)

    for i, width in enumerate([28, 24, 24, 60, 55], start=original_max + 1):
        class_ws.column_dimensions[class_ws.cell(1, i).column_letter].width = width

def compute_summary_counts(all_tasks):
    counts          = Counter()
    ref_counts      = Counter()
    flaw_counts     = Counter()
    sequence_counts = Counter()

    for task in all_tasks:
        raw_seq       = [CATEGORY_TO_STATE[s] for s in task["steps"] if s in CATEGORY_TO_STATE]
        collapsed_seq = collapse_sequence(raw_seq)
        if not collapsed_seq:
            continue
        category = classify(collapsed_seq)
        counts[category] += 1
        sequence_counts[tuple(collapsed_seq)] += 1
        if task["condition"] == "Reference":
            ref_counts[category] += 1
        elif task["condition"] == "Flawed":
            flaw_counts[category] += 1

    return counts, ref_counts, flaw_counts, sequence_counts


def build_summary_ws(wb_out, counts, ref_counts, flaw_counts, sequence_counts):
    ws          = wb_out.create_sheet("Summary")
    normal_font = Font(size=11)
    bold_font   = Font(bold=True, size=11)

    ws.column_dimensions["A"].width = 26
    ws.column_dimensions["B"].width = 10
    ws.column_dimensions["C"].width = 10
    ws.column_dimensions["D"].width = 10
    ws.column_dimensions["E"].width = 10
    ws.column_dimensions["F"].width = 10
    ws.column_dimensions["G"].width = 10

    total      = sum(counts.values())
    ref_total  = sum(ref_counts.values())
    flaw_total = sum(flaw_counts.values())

    row = 1

    for col, val in enumerate(
        ["Trajectory Class", "All N", "All %", "Ref N", "Ref %", "Flaw N", "Flaw %"],
        start=1,
    ):
        style_header(ws.cell(row, col), val)
    ws.row_dimensions[row].height = 20
    row += 1

    for cat in CLASS_ORDER:
        n      = counts.get(cat, 0)
        ref_n  = ref_counts.get(cat, 0)
        flaw_n = flaw_counts.get(cat, 0)
        if n == 0 and ref_n == 0 and flaw_n == 0:
            continue

        fill = CLASS_FILLS.get(cat, "FFFFFF")

        c1 = ws.cell(row, 1, value=cat)
        c1.font      = bold_font
        c1.fill      = PatternFill("solid", fgColor=fill)
        c1.border    = copy(CELL_BORDER)
        c1.alignment = Alignment(vertical="center")

        for col, (n_val, tot) in enumerate(
            [(n, total), (ref_n, ref_total), (flaw_n, flaw_total)],
            start=0,
        ):
            cn = ws.cell(row, 2 + col * 2, value=n_val)
            cn.font = normal_font; cn.border = copy(CELL_BORDER)
            cn.alignment = Alignment(horizontal="center", vertical="center")

            cp = ws.cell(row, 3 + col * 2, value=n_val / tot if tot else 0)
            cp.number_format = "0.0%"
            cp.font = normal_font; cp.border = copy(CELL_BORDER)
            cp.alignment = Alignment(horizontal="center", vertical="center")

        ws.row_dimensions[row].height = 20
        row += 1

    for col, val in enumerate(
        ["TOTAL", total, 1.0, ref_total, 1.0, flaw_total, 1.0],
        start=1,
    ):
        c = ws.cell(row, col, value=val)
        c.font   = bold_font
        c.fill   = copy(HEADER_FILL)
        c.border = copy(CELL_BORDER)
        c.alignment = Alignment(
            horizontal="center" if col > 1 else "left",
            vertical="center",
        )
        if col in (3, 5, 7):
            c.number_format = "0.0%"
    ws.row_dimensions[row].height = 20
    row += 2

    for col, val in enumerate(["Sequence", "N", "%", "Trajectory Class"], start=1):
        style_header(ws.cell(row, col), val)
    ws.row_dimensions[row].height = 20
    row += 1

    for seq, n in sorted(sequence_counts.items(), key=lambda x: (-x[1], x[0])):
        cat  = classify(list(seq))
        pct  = n / total if total else 0
        fill = CLASS_FILLS.get(cat, "FFFFFF")

        c1           = ws.cell(row, 1, value=" \u2192 ".join(STATE_FULL.get(s, s) for s in seq))
        c1.font      = normal_font
        c1.border    = copy(CELL_BORDER)
        c1.alignment = Alignment(vertical="center")

        c2           = ws.cell(row, 2, value=n)
        c2.font      = normal_font
        c2.border    = copy(CELL_BORDER)
        c2.alignment = Alignment(horizontal="center", vertical="center")

        c3               = ws.cell(row, 3, value=pct)
        c3.number_format = "0.0%"
        c3.font          = normal_font
        c3.border        = copy(CELL_BORDER)
        c3.alignment     = Alignment(horizontal="center", vertical="center")

        c4      = ws.cell(row, 4, value=cat)
        c4.font = bold_font
        c4.fill = PatternFill("solid", fgColor=fill)
        c4.border    = copy(CELL_BORDER)
        c4.alignment = Alignment(vertical="center")

        ws.row_dimensions[row].height = 20
        row += 1


wb_in        = load_workbook(INPUT_FILE)
theme_colors = parse_theme_colors(wb_in)

all_tasks = []
for ws in wb_in.worksheets:
    if normalize_text(ws.title) in SKIP_TABS:
        continue
    parsed = parse_tab_name(ws.title)
    if parsed is None:
        continue
    _, group = parsed
    all_tasks.extend(process_sheet(ws, group, theme_colors))

wb_out = Workbook()
wb_out.remove(wb_out.active)

traj_ws          = build_trajectories_ws(wb_out, all_tasks)
merged_ws        = build_merged_ws(wb_out, traj_ws)
unique_merged_ws, grouped = build_unique_merged_ws(wb_out, merged_ws, all_tasks)

build_classification_ws(wb_out, unique_merged_ws, grouped)

counts, ref_counts, flaw_counts, sequence_counts = compute_summary_counts(all_tasks)

build_summary_ws(wb_out, counts, ref_counts, flaw_counts, sequence_counts)
wb_out.move_sheet("Summary", offset=-len(wb_out.sheetnames) + 1)

wb_out.save(OUTPUT_FILE)
print(f"Saved: {OUTPUT_FILE}")
print(f"Total task rows: {len(all_tasks)}")
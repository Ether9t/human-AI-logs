import re
import math
from collections import Counter, defaultdict
from xml.etree import ElementTree as ET
from openpyxl import load_workbook, Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

INPUT_FILE  = "label/participants/participant_chat.xlsx"
OUTPUT_FILE = "label/trajectory_analysis.xlsx"

ROW_FILLS = {
    "red":    PatternFill(fill_type="solid", fgColor="F4CCCC"),
    "green":  PatternFill(fill_type="solid", fgColor="D9EAD3"),
    "yellow": PatternFill(fill_type="solid", fgColor="FFF2CC"),
    "orange": PatternFill(fill_type="solid", fgColor="FCE5CD"),
}

OPEN_CODE_COLUMN  = "Open Code"
TASK_COLOR_COLUMN = "Action"

EXCLUDE_SHEETS = {"example", "summary", "color"}

TASK_COLORS = {
    1: (251, 242, 208),
    2: (221, 233, 213),
    3: (206, 218, 245),
    4: (245, 230, 208),
}

CATEGORY_MAP = {
    "requesting direct answer":         "I",
    "requesting information":           "I",
    "requesting clarification":         "U",
    "requesting justification":         "U",
    "challenging the agent":            "C",
    "proposing an alternative":         "C",
    "requesting re-analysis":           "V",
    "requesting result verification":   "V",
    "requesting data validation":       "V",
    "requesting assumption validation": "V",
}

SENSEMAKING = {"I", "U"}
EVALUATION  = {"V", "C"}

GROUPS = {
    "A1": {1: ("Steam",   1, "Reference"), 2: ("Steam",   2, "Flawed"),
           3: ("Instacart", 3, "Reference"), 4: ("Instacart", 4, "Flawed")},
    "A2": {1: ("Steam",   1, "Flawed"),   2: ("Steam",   2, "Reference"),
           3: ("Instacart", 3, "Flawed"),   4: ("Instacart", 4, "Reference")},
    "B1": {1: ("Instacart", 1, "Reference"), 2: ("Instacart", 2, "Flawed"),
           3: ("Steam",   3, "Reference"), 4: ("Steam",   4, "Flawed")},
    "B2": {1: ("Instacart", 1, "Flawed"),   2: ("Instacart", 2, "Reference"),
           3: ("Steam",   3, "Flawed"),   4: ("Steam",   4, "Reference")},
    "C1": {1: ("Steam",   3, "Reference"), 2: ("Steam",   4, "Flawed"),
           3: ("Instacart", 1, "Reference"), 4: ("Instacart", 2, "Flawed")},
    "C2": {1: ("Steam",   3, "Flawed"),   2: ("Steam",   4, "Reference"),
           3: ("Instacart", 1, "Flawed"),   4: ("Instacart", 2, "Reference")},
    "D1": {1: ("Instacart", 3, "Reference"), 2: ("Instacart", 4, "Flawed"),
           3: ("Steam",   1, "Reference"), 4: ("Steam",   2, "Flawed")},
    "D2": {1: ("Instacart", 3, "Flawed"),   2: ("Instacart", 4, "Reference"),
           3: ("Steam",   1, "Flawed"),   4: ("Steam",   2, "Reference")},
}

TRAJECTORY_ORDER = [
    "Focused Engagement",
    "Mode Shifting",
    "Escalating Scrutiny",
    "Reorienting Inquiry",
    "Iterative Scrutiny",
]


def normalize_text(x):
    if x is None:
        return ""
    return str(x).strip().lower()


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
    if tint is None or tint == 0:
        return rgb
    result = []
    for value in rgb:
        if tint < 0:
            new_value = value * (1.0 + tint)
        else:
            new_value = value * (1.0 - tint) + 255 * tint
        result.append(max(0, min(255, round(new_value))))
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
        if tag == "srgbClr":
            val = color_child.attrib.get("val")
        elif tag == "sysClr":
            val = color_child.attrib.get("lastClr")
        else:
            val = None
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
        value = color.rgb[-6:]
        try:
            return tuple(int(value[i:i+2], 16) for i in (0, 2, 4))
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


def find_header(ws, name):
    target = normalize_text(name)
    for cell in ws[1]:
        if normalize_text(cell.value) == target:
            return cell.column
    headers = [str(c.value) for c in ws[1] if c.value is not None]
    raise ValueError(f"{ws.title}: cannot find column '{name}'. Headers: {headers}")


def first_open_code(value):
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    parts = re.split(r"[\n;,|/]+", text)
    for part in parts:
        key = normalize_text(part)
        if key in CATEGORY_MAP:
            return CATEGORY_MAP[key]
    return CATEGORY_MAP.get(normalize_text(text))


def collapse_sequence(seq):
    out = []
    for x in seq:
        if not out or out[-1] != x:
            out.append(x)
    return out


def orientation(state):
    if state in SENSEMAKING:
        return "S"
    if state in EVALUATION:
        return "E"
    return None


def classify(seq):
    seq = collapse_sequence(seq)
    if not seq:
        return "No AI Interaction"
    if len(set(seq)) == 1:
        return "Focused Engagement"
    ors = [orientation(x) for x in seq]
    if len(set(ors)) == 1:
        return "Mode Shifting"
    directions = set()
    for a, b in zip(ors, ors[1:]):
        if a != b:
            directions.add((a, b))
    if ("S", "E") in directions and ("E", "S") in directions:
        return "Iterative Scrutiny"
    if ("S", "E") in directions:
        return "Escalating Scrutiny"
    if ("E", "S") in directions:
        return "Reorienting Inquiry"
    return "Unclassified"


wb           = load_workbook(INPUT_FILE)
theme_colors = parse_theme_colors(wb)

records           = []
all_flawed_records = []
all_reference_records = []

for ws in wb.worksheets:
    if normalize_text(ws.title) in EXCLUDE_SHEETS:
        continue
    parsed = parse_tab_name(ws.title)
    if parsed is None:
        continue

    participant_num, group = parsed
    participant            = f"P{participant_num}{group}"
    open_code_col          = find_header(ws, OPEN_CODE_COLUMN)
    task_color_col         = find_header(ws, TASK_COLOR_COLUMN)

    task_sequences     = {1: [], 2: [], 3: [], 4: []}
    detected_positions = set()

    for row in range(2, ws.max_row + 1):
        rgb      = cell_rgb(ws.cell(row, task_color_col), theme_colors)
        position = task_position_from_rgb(rgb)
        if position is None:
            continue
        state = first_open_code(ws.cell(row, open_code_col).value)
        if state:
            detected_positions.add(position)
            task_sequences[position].append(state)

    for position in range(1, 5):
        dataset, error_type, condition = GROUPS[group][position]
        raw_seq       = task_sequences[position]
        collapsed_seq = collapse_sequence(raw_seq)
        if position not in detected_positions:
            {"Flawed": all_flawed_records, "Reference": all_reference_records}[condition].append({
                    "Participant":        participant,
                    "Participant_Number": participant_num,
                    "Group":              group,
                    "Position":           position,
                    "Dataset":            dataset,
                    "Error_Type":         f"Type {error_type}",
                    "Condition":          condition,
                    "Trajectory":         "No AI Interaction",
                    "Collapsed_Sequence": "",
                })
            continue

        trajectory    = classify(collapsed_seq)

        record = {
            "Participant":        participant,
            "Participant_Number": participant_num,
            "Group":              group,
            "Position":           position,
            "Dataset":            dataset,
            "Error_Type":         f"Type {error_type}",
            "Condition":          condition,
            "Trajectory":         trajectory,
            "Raw_Sequence":       " -> ".join(raw_seq),
            "Collapsed_Sequence": " -> ".join(collapsed_seq),
        }
        records.append(record)
        {"Flawed": all_flawed_records, "Reference": all_reference_records}[condition].append(record)

records.sort(key=lambda x: (x["Participant_Number"], x["Position"]))
all_flawed_records.sort(key=lambda x: (x["Participant_Number"], x["Position"]))
all_reference_records.sort(key=lambda x: (x["Participant_Number"], x["Position"]))

condition_counts    = defaultdict(lambda: {"Reference": 0, "Flawed": 0})
no_ai_counts        = {"Reference": 0, "Flawed": 0}
total_per_condition = {"Reference": 0, "Flawed": 0}

for ws in wb.worksheets:
    if normalize_text(ws.title) in EXCLUDE_SHEETS:
        continue
    parsed = parse_tab_name(ws.title)
    if parsed is None:
        continue
    _, group = parsed
    for position in range(1, 5):
        _, _, condition = GROUPS[group][position]
        total_per_condition[condition] += 1

for r in records:
    condition_counts[r["Trajectory"]][r["Condition"]] += 1

reference_total    = sum(1 for r in records if r["Condition"] == "Reference")
flawed_total       = sum(1 for r in records if r["Condition"] == "Flawed")
total_tasks        = len(records)
ref_grand_total    = total_per_condition["Reference"]
flaw_grand_total   = total_per_condition["Flawed"]
no_ai_counts["Reference"] = ref_grand_total  - reference_total
no_ai_counts["Flawed"]    = flaw_grand_total - flawed_total
no_ai_total = no_ai_counts["Reference"] + no_ai_counts["Flawed"]

out = Workbook()
out.remove(out.active)

header_fill = PatternFill(fill_type="solid", fgColor="D9EAF7")

# Trajectory per episode (Flawed and Reference). Manually collected outcomes (detection,
# accuracy, confidence, who surfaced first) live in label/participants/participant_results.xlsx
# and are never written by this script.
for sheet_name, sheet_records in (("Flawed Trajectories", all_flawed_records),
                                  ("Reference Trajectories", all_reference_records)):
    ws_traj = out.create_sheet(sheet_name)
    ws_traj.append([
        "Participant", "Group", "Position", "Dataset", "Error Type",
        "Trajectory", "Collapsed Sequence",
    ])
    for r in sheet_records:
        ws_traj.append([
            r["Participant"], r["Group"], r["Position"], r["Dataset"],
            r["Error_Type"] if r["Condition"] == "Flawed" else "",
            r["Trajectory"], r["Collapsed_Sequence"],
        ])
        if r["Trajectory"] == "No AI Interaction":
            for col in range(1, 8):
                ws_traj.cell(ws_traj.max_row, col).fill = ROW_FILLS["red"]

ws_counts = out.create_sheet("Trajectory Counts")
ws_counts.append([
    "Trajectory", "Reference N", "Reference %",
    "Flawed N", "Flawed %", "Total N", "Total %",
])
for trajectory in TRAJECTORY_ORDER:
    ref_n   = condition_counts[trajectory]["Reference"]
    flaw_n  = condition_counts[trajectory]["Flawed"]
    total_n = ref_n + flaw_n
    ws_counts.append([
        trajectory,
        ref_n,  ref_n  / reference_total if reference_total else 0,
        flaw_n, flaw_n / flawed_total    if flawed_total    else 0,
        total_n, total_n / total_tasks   if total_tasks     else 0,
    ])
ws_counts.append(["TOTAL", reference_total, 1, flawed_total, 1, total_tasks, 1])
for row in range(2, ws_counts.max_row + 1):
    ws_counts.cell(row, 3).number_format = "0.0%"
    ws_counts.cell(row, 5).number_format = "0.0%"
    ws_counts.cell(row, 7).number_format = "0.0%"

ws_counts.append([])
ws_counts.append([])
no_ai_header_row = ws_counts.max_row + 3
ws_counts.cell(no_ai_header_row, 1).value = "No AI Interaction"
ws_counts.cell(no_ai_header_row, 2).value = "Reference N"
ws_counts.cell(no_ai_header_row, 3).value = "Reference %"
ws_counts.cell(no_ai_header_row, 4).value = "Flawed N"
ws_counts.cell(no_ai_header_row, 5).value = "Flawed %"
ws_counts.cell(no_ai_header_row, 6).value = "Total N"
ws_counts.cell(no_ai_header_row, 7).value = "Total %"

no_ai_data_row = no_ai_header_row + 1
ws_counts.cell(no_ai_data_row, 1).value = "No AI Interaction"
ws_counts.cell(no_ai_data_row, 2).value = no_ai_counts["Reference"]
ws_counts.cell(no_ai_data_row, 3).value = no_ai_counts["Reference"] / ref_grand_total if ref_grand_total else 0
ws_counts.cell(no_ai_data_row, 4).value = no_ai_counts["Flawed"]
ws_counts.cell(no_ai_data_row, 5).value = no_ai_counts["Flawed"] / flaw_grand_total if flaw_grand_total else 0
ws_counts.cell(no_ai_data_row, 6).value = no_ai_total
ws_counts.cell(no_ai_data_row, 7).value = no_ai_total / (ref_grand_total + flaw_grand_total) if (ref_grand_total + flaw_grand_total) else 0

no_ai_total_row = no_ai_header_row + 2
ws_counts.cell(no_ai_total_row, 1).value = "TOTAL (incl. no interaction)"
ws_counts.cell(no_ai_total_row, 2).value = ref_grand_total
ws_counts.cell(no_ai_total_row, 3).value = 1
ws_counts.cell(no_ai_total_row, 4).value = flaw_grand_total
ws_counts.cell(no_ai_total_row, 5).value = 1
ws_counts.cell(no_ai_total_row, 6).value = ref_grand_total + flaw_grand_total
ws_counts.cell(no_ai_total_row, 7).value = 1

for row in (no_ai_data_row, no_ai_total_row):
    ws_counts.cell(row, 3).number_format = "0.0%"
    ws_counts.cell(row, 5).number_format = "0.0%"
    ws_counts.cell(row, 7).number_format = "0.0%"

for ws in out.worksheets:
    for cell in ws[1]:
        cell.font      = Font(bold=True)
        cell.fill      = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.freeze_panes    = "A2"
    ws.auto_filter.ref = ws.dimensions
    for col in range(1, ws.max_column + 1):
        max_len = max(
            (len(str(ws.cell(row, col).value))
             for row in range(1, ws.max_row + 1)
             if ws.cell(row, col).value is not None),
            default=0,
        )
        ws.column_dimensions[get_column_letter(col)].width = min(max(max_len + 2, 12), 35)

for cell in ws_counts[no_ai_header_row]:
    cell.font      = Font(bold=True)
    cell.fill      = header_fill
    cell.alignment = Alignment(horizontal="center", vertical="center")

out.save(OUTPUT_FILE)
print(f"Saved: {OUTPUT_FILE}")
print(f"Total tasks (with AI interaction): {total_tasks}")
print(f"Reference tasks: {reference_total}")
print(f"Flawed tasks: {flawed_total}")
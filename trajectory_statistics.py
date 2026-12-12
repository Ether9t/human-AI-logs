"""Trajectory analysis and statistics, all in one workbook: label/trajectory_statistics.xlsx

Merges the former calculate_color.py (colour-coded sequences), task_trajectories.py
(per-episode trajectory classes) and task_trajectories_stat.py (per-trajectory statistics).
Inputs (read only): label/participants/participant_chat.xlsx, label/participants/participant_results.xlsx
"""
from collections import Counter
from collections import Counter, defaultdict
from copy import copy
from openpyxl import load_workbook, Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from xml.etree import ElementTree as ET
import math
import re

OUTPUT_FILE = "label/trajectory_statistics.xlsx"


def build_trajectory_sheets(out):
    """Per-episode trajectory classes and counts (was task_trajectories.py)."""
    INPUT_FILE  = "label/participants/participant_chat.xlsx"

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

    print(f"Total tasks (with AI interaction): {total_tasks}")
    print(f"Reference tasks: {reference_total}")
    print(f"Flawed tasks: {flawed_total}")


def build_color_sheets(wb_out):
    """Colour-coded sequences and the sequence classes (was calculate_color.py)."""
    INPUT_FILE  = "label/participants/participant_chat.xlsx"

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


    traj_ws          = build_trajectories_ws(wb_out, all_tasks)
    merged_ws        = build_merged_ws(wb_out, traj_ws)
    unique_merged_ws, grouped = build_unique_merged_ws(wb_out, merged_ws, all_tasks)

    build_classification_ws(wb_out, unique_merged_ws, grouped)

    counts, ref_counts, flaw_counts, sequence_counts = compute_summary_counts(all_tasks)

    build_summary_ws(wb_out, counts, ref_counts, flaw_counts, sequence_counts)

    print(f"Total task rows: {len(all_tasks)}")


def build_statistics_sheets(wb):
    """Statistics per trajectory (was task_trajectories_stat.py)."""
    # Manually collected outcomes (read-only input, never modified by any script)
    RESULTS_FILE    = "label/participants/participant_results.xlsx"
    RESULTS_SHEET   = "Full"   # all 96 tasks (Reference + Flawed); Detection/Accuracy only exist for Flawed
    FLAW_SHEET      = "Flaw"   # Flawed-task outcomes; only used here for the "First" column
    # Trajectory per episode, generated by task_trajectories.py (read-only here)
    TRAJECTORY_SHEETS = ["Flawed Trajectories", "Reference Trajectories"]
    # Statistics are written to their own file so nothing above is overwritten
    # One sheet per scope; every sheet has the same layout
    SCOPES = [("Reference", "Reference"), ("Flawed", "Flawed")]

    # Per-task questionnaire items (item name -> start of the header in the Full sheet)
    RATING_ITEMS = [
        ("Confidence", "How confident are you"),
        ("Trust",      "To what extent did you trust"),
        ("Difficulty", "How difficult did you find"),
        ("Steering",   "How much additional steering"),
        ("Effort",     "How much mental effort"),
    ]

    ROW_FILLS = {
        "red":    PatternFill(fill_type="solid", fgColor="F4CCCC"),
        "green":  PatternFill(fill_type="solid", fgColor="D9EAD3"),
        "yellow": PatternFill(fill_type="solid", fgColor="FFF2CC"),
        "orange": PatternFill(fill_type="solid", fgColor="FCE5CD"),
    }

    HEADER_FILL = PatternFill(fill_type="solid", fgColor="D9EAF7")
    THIN_GRAY   = Side(style="thin", color="D9D9D9")
    CELL_BORDER = Border(
        left=THIN_GRAY, right=THIN_GRAY,
        top=THIN_GRAY,  bottom=THIN_GRAY,
    )

    TRAJECTORY_ORDER = [
        "Focused Engagement",
        "Mode Shifting",
        "Escalating Scrutiny",
        "Reorienting Inquiry",
        "Iterative Scrutiny",
        "No AI Interaction",
    ]

    SUBTYPE_ORDER = [
        "Information Seeking",
        "Understanding",
        "Verification",
        "Challenge",
    ]

    SUBTYPE_MAP = {
        "i":                  "Information Seeking",
        "information seeking": "Information Seeking",
        "u":                  "Understanding",
        "understanding":      "Understanding",
        "v":                  "Verification",
        "verification":       "Verification",
        "c":                  "Challenge",
        "challenge":          "Challenge",
    }

    SUBTYPE_FILLS = {
        "Information Seeking": PatternFill(fill_type="solid", fgColor="FCE8A6"),
        "Understanding":       PatternFill(fill_type="solid", fgColor="CFE2F3"),
        "Verification":        PatternFill(fill_type="solid", fgColor="D9EAD3"),
        "Challenge":           PatternFill(fill_type="solid", fgColor="F9CB9C"),
    }

    TRAJECTORY_FILLS = {
        "Focused Engagement":  PatternFill(fill_type="solid", fgColor="FCE8A6"),
        "Mode Shifting":       PatternFill(fill_type="solid", fgColor="CFE2F3"),
        "Escalating Scrutiny": PatternFill(fill_type="solid", fgColor="D9EAD3"),
        "Reorienting Inquiry": PatternFill(fill_type="solid", fgColor="F9CB9C"),
        "Iterative Scrutiny":  PatternFill(fill_type="solid", fgColor="F6B26B"),
        "No AI Interaction":   PatternFill(fill_type="solid", fgColor="F4CCCC"),
    }


    def parse_binary(value):
        if value is None:
            return None
        text = str(value).strip().lower()
        if text in {"1", "yes", "y", "true", "detected", "correct"}:
            return 1
        if text in {"0", "no", "n", "false", "not detected", "incorrect"}:
            return 0
        return None


    def parse_number(value):
        if value is None:
            return None
        text = str(value).strip()
        if not text or text.lower() in {"n/a", "na", "nan", "none", "missing", "-"}:
            return None
        try:
            return float(text)
        except ValueError:
            return None


    def mean(values):
        if not values:
            return None
        return sum(values) / len(values)


    def sample_sd(values):
        if len(values) < 2:
            return None
        m = mean(values)
        return (sum((x - m) ** 2 for x in values) / (len(values) - 1)) ** 0.5


    def parse_focused_subtype(value):
        if value is None:
            return None
        text = str(value).strip()
        if not text:
            return None
        normalized = text.lower().replace("→", "->").replace("—>", "->").strip()
        parts = [p.strip() for p in normalized.split("->") if p.strip()]
        if len(parts) == 1:
            return SUBTYPE_MAP.get(parts[0])
        mapped = [SUBTYPE_MAP.get(p) for p in parts]
        if mapped and all(x is not None for x in mapped) and len(set(mapped)) == 1:
            return mapped[0]
        return None


    def style_header(cell, value, fill=None):
        cell.value     = value
        cell.font      = Font(bold=True, size=11)
        cell.fill      = copy(fill) if fill else copy(HEADER_FILL)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border    = copy(CELL_BORDER)


    def style_cell(cell, value, fill=None, bold=False, number_format=None, align="left"):
        cell.value     = value
        cell.font      = Font(bold=bold, size=11)
        cell.border    = copy(CELL_BORDER)
        cell.alignment = Alignment(horizontal=align, vertical="center")
        if fill:
            cell.fill = copy(fill)
        if number_format:
            cell.number_format = number_format


    def write_stat_block(ws, row, label, episodes, fill=None):
        d = [e["detection"] for e in episodes if e["detection"] is not None]
        a = [e["accuracy"]  for e in episodes if e["accuracy"]  is not None]

        style_cell(ws.cell(row, 1), label, fill=fill, bold=True)
        style_cell(ws.cell(row, 2), len(episodes), align="center")
        style_cell(ws.cell(row, 3), f"{sum(d)}/{len(d)}" if d else "N/A", align="center")
        style_cell(ws.cell(row, 4), sum(d) / len(d) if d else None,
                   number_format="0.0%", align="center")
        style_cell(ws.cell(row, 5), f"{sum(a)}/{len(a)}" if a else "N/A", align="center")
        style_cell(ws.cell(row, 6), sum(a) / len(a) if a else None,
                   number_format="0.0%", align="center")
        for i, (name, _) in enumerate(RATING_ITEMS):
            vals = [e[name] for e in episodes if e[name] is not None]
            base = 7 + i * 3
            style_cell(ws.cell(row, base),     len(vals) if vals else None, align="center")
            style_cell(ws.cell(row, base + 1), mean(vals),      number_format="0.00", align="center")
            style_cell(ws.cell(row, base + 2), sample_sd(vals), number_format="0.00", align="center")
        return row + 1


    def read_table(path, sheet):
        ws = load_workbook(path, data_only=True)[sheet]
        cols = {str(c.value).strip(): c.column for c in ws[1] if c.value is not None}
        return ws, cols


    # ---- Trajectory per (participant, position), Flawed + Reference ----
    traj_wb = wb  # trajectory sheets built above, in the same workbook
    trajectory_of = {}
    for sheet in TRAJECTORY_SHEETS:
        traj_ws = traj_wb[sheet]
        traj_cols = {str(c.value).strip(): c.column for c in traj_ws[1] if c.value is not None}
        for r in range(2, traj_ws.max_row + 1):
            key = (str(traj_ws.cell(r, traj_cols["Participant"]).value).split("A")[0].split("B")[0].split("C")[0].split("D")[0],
                   str(traj_ws.cell(r, traj_cols["Position"]).value))
            trajectory_of[key] = (
                traj_ws.cell(r, traj_cols["Trajectory"]).value,
                traj_ws.cell(r, traj_cols["Collapsed Sequence"]).value,
            )

    # ---- Who surfaced the issue first (manually coded, Flawed episodes only) ----
    flaw_ws, flaw_cols = read_table(RESULTS_FILE, FLAW_SHEET)
    first_of = {}
    for r in range(2, flaw_ws.max_row + 1):
        pid = flaw_ws.cell(r, flaw_cols["Participant"]).value
        if pid is None:
            continue
        first = flaw_ws.cell(r, flaw_cols["First"]).value if "First" in flaw_cols else None
        first_of[(pid, str(flaw_ws.cell(r, flaw_cols["Position"]).value))] = (
            str(first).strip() if first not in (None, "") else "Not surfaced")

    # ---- All 96 tasks ----
    ws, headers = read_table(RESULTS_FILE, RESULTS_SHEET)
    for name in ["Participant", "Position", "Situation", "Detection", "Accuracy"]:
        if name not in headers:
            raise ValueError(f"Cannot find column: {name}")
    rating_col = {}
    for name, prefix in RATING_ITEMS:
        matches = [c for h, c in headers.items() if h.startswith(prefix)]
        if len(matches) != 1:
            raise ValueError(f"Cannot find a unique column for {name}")
        rating_col[name] = matches[0]

    episodes = []
    missing  = []
    for row in range(2, ws.max_row + 1):
        participant = ws.cell(row, headers["Participant"]).value
        if participant is None:
            continue
        position  = ws.cell(row, headers["Position"]).value
        condition = ws.cell(row, headers["Situation"]).value
        trajectory, sequence_raw = trajectory_of.get((participant, str(position)), (None, None))
        if trajectory is None:
            raise ValueError(f"No trajectory for {participant}, position {position}")
        ep = {
            "participant": participant, "position": position, "condition": condition,
            "trajectory": trajectory, "sequence": sequence_raw,
            "detection": parse_binary(ws.cell(row, headers["Detection"]).value),
            "accuracy":  parse_binary(ws.cell(row, headers["Accuracy"]).value),
            "first":     first_of.get((participant, str(position))),
        }
        if condition == "Flawed":
            for var in ("detection", "accuracy"):
                if ep[var] is None:
                    missing.append((participant, position, var, None))
        for name, col in rating_col.items():
            raw = ws.cell(row, col).value
            ep[name] = parse_number(raw)
            if ep[name] is None:
                missing.append((participant, position, name, raw))
        episodes.append(ep)

    # ---- Output: one sheet per scope ----

    COLS = ["Trajectory / Subtype", "N", "Detection (n/N)", "Detection %",
            "Accuracy (n/N)", "Accuracy %"]
    for name, _ in RATING_ITEMS:
        COLS += [f"{name} N", f"{name} M", f"{name} SD"]
    NCOL = len(COLS)

    def section_title(sheet, row, title):
        style_cell(sheet.cell(row, 1), title, bold=True, fill=HEADER_FILL)
        for col in range(2, NCOL + 1):
            sheet.cell(row, col).fill = copy(HEADER_FILL)
            sheet.cell(row, col).border = copy(CELL_BORDER)
        return row + 1


    for sheet_name, cond in SCOPES:
        scope = [e for e in episodes if e["condition"] == cond]
        out_ws = wb.create_sheet(sheet_name)
        for col, header in enumerate(COLS, start=1):
            style_header(out_ws.cell(1, col), header)

        row = 2
        row = section_title(out_ws, row, "OVERALL")
        row = write_stat_block(out_ws, row, f"Overall ({sheet_name})", scope, fill=HEADER_FILL)
        row += 1

        row = section_title(out_ws, row, "BY TRAJECTORY")
        for traj in TRAJECTORY_ORDER:
            ep = [e for e in scope if e["trajectory"] == traj]
            if ep:
                row = write_stat_block(out_ws, row, traj, ep, fill=TRAJECTORY_FILLS.get(traj))
        row += 1

        fe = [e for e in scope if str(e["trajectory"]).strip() == "Focused Engagement"]
        row = section_title(out_ws, row, "FOCUSED ENGAGEMENT SUBTYPES")
        for subtype in SUBTYPE_ORDER:
            ep = [e for e in fe if parse_focused_subtype(e["sequence"]) == subtype]
            if ep:
                row = write_stat_block(out_ws, row, f"{subtype} ({len(ep) / len(fe) * 100:.1f}% of FE)",
                                       ep, fill=SUBTYPE_FILLS.get(subtype))

        if cond != "Reference":
            row += 1
            row = section_title(out_ws, row, "WHO SURFACED THE ISSUE FIRST (Flawed only)")
            for key in ["Human", "AI", "Not surfaced"]:
                ep = [e for e in scope if e["condition"] == "Flawed" and e["first"] == key]
                if ep:
                    row = write_stat_block(out_ws, row, key, ep)

        unclassified = [e for e in fe if parse_focused_subtype(e["sequence"]) is None]
        if unclassified:
            row += 1
            style_cell(out_ws.cell(row, 1), "Unclassified Focused Engagement", bold=True)
            row += 1
            for e in unclassified:
                style_cell(out_ws.cell(row, 1), f"{e['participant']}: {e['sequence']}")
                row += 1

        for col, width in enumerate([36, 6, 14, 12, 14, 12] + [11, 11, 11] * len(RATING_ITEMS), start=1):
            out_ws.column_dimensions[get_column_letter(col)].width = width
        for r in range(1, row):
            out_ws.row_dimensions[r].height = 20
        out_ws.freeze_panes = "A2"

    if missing:
        miss_ws = wb.create_sheet("Missing")
        style_header(miss_ws.cell(1, 1), "Missing / N/A values")
        for i, (participant, position, variable, value) in enumerate(missing, start=2):
            style_cell(miss_ws.cell(i, 1), f"{participant}, Position {position}: {variable} = {value}")
        miss_ws.column_dimensions["A"].width = 60



RENAMES = {
    "Trajectories": "Color Sequences",
    "Trajectory Classification": "Sequence Classes",
    "Reference": "Reference Statistics",
    "Flawed": "Flawed Statistics",
}
# Dropped as redundant: Summary (= Trajectory Counts), Merged Trajectories (= Collapsed Sequence
# column of Episodes), Unique Trajectories (= subset of Sequence Classes).
DROP = ["Summary", "Merged Trajectories", "Unique Trajectories"]
ORDER = [
    "Trajectory Counts", "Episodes", "Flawed Statistics", "Reference Statistics",
    "Sequence Classes", "Color Sequences", "Missing",
]


def merge_episode_sheets(wb):
    """Stack Flawed Trajectories and Reference Trajectories into one sheet with a Condition column."""
    from copy import copy
    ws = wb.create_sheet("Episodes")
    row_out = 1
    for cond in ("Flawed", "Reference"):
        src = wb[f"{cond} Trajectories"]
        for r_idx, row in enumerate(src.iter_rows(), start=1):
            if r_idx == 1 and cond == "Reference":
                continue
            c0 = ws.cell(row_out, 1, "Condition" if r_idx == 1 else cond)
            if r_idx == 1:
                c0._style = copy(row[0]._style)
            for c in row:
                n = ws.cell(row_out, c.column + 1, c.value)
                n._style = copy(c._style)
            if r_idx > 1:
                c0._style = copy(row[0]._style)
            row_out += 1
        for col, dim in src.column_dimensions.items():
            ws.column_dimensions[chr(ord(col) + 1)].width = dim.width
    ws.column_dimensions["A"].width = 12
    ws.freeze_panes = "A2"
    for name in ("Flawed Trajectories", "Reference Trajectories"):
        del wb[name]


if __name__ == "__main__":
    wb_all = Workbook()
    wb_all.remove(wb_all.active)
    build_trajectory_sheets(wb_all)
    build_color_sheets(wb_all)
    build_statistics_sheets(wb_all)
    for name in DROP:
        if name in wb_all.sheetnames:
            del wb_all[name]
    merge_episode_sheets(wb_all)
    for ws in list(wb_all.worksheets):
        if ws.title in RENAMES:
            ws.title = RENAMES[ws.title]
    wb_all._sheets = [wb_all[n] for n in ORDER if n in wb_all.sheetnames] + [ws for ws in wb_all.worksheets if ws.title not in ORDER]
    wb_all.active = 0
    wb_all.save(OUTPUT_FILE)
    print(f"Done - {', '.join(wb_all.sheetnames)} written to {OUTPUT_FILE}")

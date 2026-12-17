import os
import re
import math
from collections import Counter
from xml.etree import ElementTree as ET
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

FILE_PATH = "label/participants/participant_chat.xlsx"
OUTPUT_PATH = "label/open_code_statistics.xlsx"
EXCLUDE_SHEETS = ["Example", "Summary"]
VALID_ACTIONS = ["Prompt", "Response"]
ACTION_COL = "Action"
OPEN_CODE_COL = "Open Code"

CODE_MAPPING = {
    "Information Seeking": [
        "Requesting direct answer",
        "Requesting information",
        "Accepting a proposed action",
    ],
    "Understanding": [
        "Requesting clarification",
        "Requesting justification",
    ],
    "Challenge": [
        "Challenging the agent",
        "Proposing an alternative",
    ],
    "Verification": [
        "Requesting re-analysis",
        "Requesting result verification",
        "Requesting data validation",
        "Requesting assumption validation",
    ],
    "Agent Behavior": [
        "Relying on pre-existing analysis",
        "Exposing an assumption",
        "Identifying an issue",
        "Correcting the result",
    ],
}

CODE_TO_CATEGORY = {
    code: category
    for category, codes in CODE_MAPPING.items()
    for code in codes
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
    root = ET.fromstring(wb.loaded_theme)
    ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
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

def parse_codes(value):
    if value is None or (isinstance(value, float) and value != value):
        return []
    return [
        code.strip()
        for code in str(value).split(",")
        if code.strip()
    ]

def calculate_summary(codes_lists):
    all_codes = [
        code
        for codes in codes_lists
        for code in codes
        if code in CODE_TO_CATEGORY
    ]

    total_code_count = len(all_codes)
    code_counts = Counter(all_codes)

    small_code_rows = []
    for category, codes in CODE_MAPPING.items():
        for code in codes:
            count = code_counts.get(code, 0)
            small_code_rows.append({
                "Category": category,
                "Open Code": code,
                "Count": count,
                "Percent": count / total_code_count if total_code_count > 0 else 0,
            })

    category_counts = Counter(CODE_TO_CATEGORY[code] for code in all_codes)

    category_rows = []
    for category in CODE_MAPPING:
        count = category_counts.get(category, 0)
        category_rows.append({
            "Category": category,
            "Count": count,
            "Percent": count / total_code_count if total_code_count > 0 else 0,
        })

    return category_rows, small_code_rows, total_code_count

wb = load_workbook(FILE_PATH)
theme_colors = parse_theme_colors(wb)

buckets = {
    "overall":             [],
    "prompt":              [],
    "response":            [],
    "reference":           [],
    "reference_prompt":    [],
    "reference_response":  [],
    "flawed":              [],
    "flawed_prompt":       [],
    "flawed_response":     [],
}

sens_all  = {"all": [], "reference": [], "flawed": []}
sens_main = {"all": [], "reference": [], "flawed": []}

for ws in wb.worksheets:
    if ws.title.strip() in {"Summary", "Example", "Color"}:
        continue

    parsed = parse_tab_name(ws.title)
    if parsed is None:
        continue

    _, group = parsed

    headers = [c.value for c in ws[1]]
    try:
        action_col_idx = headers.index(ACTION_COL) + 1
        open_code_col_idx = headers.index(OPEN_CODE_COL) + 1
    except ValueError:
        continue

    for row in range(2, ws.max_row + 1):
        action = str(ws.cell(row, action_col_idx).value or "").strip()
        if action not in VALID_ACTIONS:
            continue

        open_code_val = ws.cell(row, open_code_col_idx).value
        # Main label only: the first listed open code (consistent with
        # trajectory_statistics.py); secondary codes are ignored.
        all_codes_row = parse_codes(open_code_val if open_code_val is not None else "")
        codes = all_codes_row[:1]
        rgb = cell_rgb(ws.cell(row, action_col_idx), theme_colors)
        position = task_position_from_rgb(rgb)
        condition = GROUPS[group][position][2] if position is not None else None

        if action == "Prompt":
            # Complete version: every code on the prompt is counted.
            for key in ["all", condition.lower() if condition else None]:
                if key:
                    sens_all[key].append(all_codes_row)
                    sens_main[key].append(codes)

        buckets["overall"].append(codes)

        if action == "Prompt":
            buckets["prompt"].append(codes)
        else:
            buckets["response"].append(codes)

        if condition == "Reference":
            buckets["reference"].append(codes)
            if action == "Prompt":
                buckets["reference_prompt"].append(codes)
            else:
                buckets["reference_response"].append(codes)
        elif condition == "Flawed":
            buckets["flawed"].append(codes)
            if action == "Prompt":
                buckets["flawed_prompt"].append(codes)
            else:
                buckets["flawed_response"].append(codes)

SECTIONS = [
    ("All",                "overall"),
    ("User",               "prompt"),
    ("AI",                 "response"),
    ("Reference - All",    "reference"),
    ("Reference - User",   "reference_prompt"),
    ("Reference - AI",     "reference_response"),
    ("Flawed - All",       "flawed"),
    ("Flawed - User",      "flawed_prompt"),
    ("Flawed - AI",        "flawed_response"),
]

# ---- One sheet: every block has the main label (first code) and, for user prompts, all labels ----
# Background colour = scope (all / Reference / Flawed); title and header colour = who (all / user / AI).
SCOPE_FILL = {"All": "EEEEEE", "Reference": "E6F4EA", "Flawed": "FCE8E6"}
WHO_FILL = {"All": "E0E0E0", "User": "D2E3FC", "AI": "E4DDF7"}
# (title, scope, who, main-label bucket, all-label bucket or None)
SECTIONS = [
    ("All",              "All",       "All",  "overall",            None),
    ("User",             "All",       "User", "prompt",             "all"),
    ("AI",               "All",       "AI",   "response",           None),
    ("Reference - All",  "Reference", "All",  "reference",          None),
    ("Reference - User", "Reference", "User", "reference_prompt",   "reference"),
    ("Reference - AI",   "Reference", "AI",   "reference_response", None),
    ("Flawed - All",     "Flawed",    "All",  "flawed",             None),
    ("Flawed - User",    "Flawed",    "User", "flawed_prompt",      "flawed"),
    ("Flawed - AI",      "Flawed",    "AI",   "flawed_response",    None),
]
USER_CATEGORIES = [c for c in CODE_MAPPING if c != "Agent Behavior"]
THIN = Side(style="thin", color="D9D9D9")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def fill(hex_color):
    return PatternFill("solid", fgColor=hex_color)


def keep(who, category):
    """Which categories appear in a block: user blocks have no agent codes and AI blocks no user codes."""
    if who == "User":
        return category in USER_CATEGORIES
    if who == "AI":
        return category == "Agent Behavior"
    return True


def write_block(ws, row, title, scope, who, main_codes, all_codes):
    cat_m, code_m, tot_m = calculate_summary(main_codes)
    if all_codes is not None:
        cat_a, code_a, tot_a = calculate_summary(all_codes)
        n_prompts = sum(1 for c in all_codes if any(x in CODE_TO_CATEGORY for x in c))
        n_multi = sum(1 for c in all_codes if sum(x in CODE_TO_CATEGORY for x in c) > 1)
        heading = f"{title} - {n_prompts} prompts (multi-code: {n_multi})"
    else:
        cat_a = code_a = None
        tot_a = None
        heading = f"{title} - {tot_m}"

    headers_left = ["Category", "Main N", "Main %"] + (["All-label N", "All-label %"] if all_codes is not None else [])
    headers_right = ["Category", "Open Code", "Main N", "Main %"] + (["All-label N", "All-label %"] if all_codes is not None else [])
    LEFT, RIGHT = 1, 7   # first column of the category table and of the open-code table
    last_col = RIGHT + len(headers_right) - 1

    left_rows = []
    for i, r in enumerate(cat_m):
        if keep(who, r["Category"]):
            vals = [r["Category"], r["Count"], float(r["Percent"])]
            if all_codes is not None:
                vals += [cat_a[i]["Count"], float(cat_a[i]["Percent"])]
            left_rows.append(vals)
    left_rows.append(["Total", tot_m, 1.0] + ([tot_a, 1.0] if all_codes is not None else []))

    right_rows = []
    for i, r in enumerate(code_m):
        if keep(who, r["Category"]):
            vals = [r["Category"], r["Open Code"], r["Count"], float(r["Percent"])]
            if all_codes is not None:
                vals += [code_a[i]["Count"], float(code_a[i]["Percent"])]
            right_rows.append(vals)
    right_rows.append(["Total", "", tot_m, 1.0] + ([tot_a, 1.0] if all_codes is not None else []))

    height = max(len(left_rows), len(right_rows))
    # background of the whole block = scope colour
    for r in range(row, row + height + 2):
        for c in range(1, last_col + 1):
            ws.cell(r, c).fill = fill(SCOPE_FILL[scope])
    # title row and header row = who colour
    ws.cell(row, 1, heading).font = Font(bold=True, size=12)
    for c in range(1, last_col + 1):
        ws.cell(row, c).fill = fill(WHO_FILL[who])
    for start, headers in ((LEFT, headers_left), (RIGHT, headers_right)):
        for j, h in enumerate(headers):
            cell = ws.cell(row + 1, start + j, h)
            cell.font = Font(bold=True)
            cell.fill = fill(WHO_FILL[who])
            cell.border = BORDER
            cell.alignment = Alignment(horizontal="center", vertical="center")
    for start, rows_ in ((LEFT, left_rows), (RIGHT, right_rows)):
        for k, vals in enumerate(rows_):
            for j, v in enumerate(vals):
                cell = ws.cell(row + 2 + k, start + j, v)
                cell.border = BORDER
                if isinstance(v, float):
                    cell.number_format = "0.0%"
                if vals[0] == "Total":
                    cell.font = Font(bold=True)
    return row + height + 4


os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
out = Workbook()
ws = out.active
ws.title = "Open Code Statistics"
row = 1
for title, scope, who, main_key, all_key in SECTIONS:
    row = write_block(ws, row, title, scope, who, buckets[main_key], sens_all[all_key] if all_key else None)

for col, width in zip("ABCDEFGHIJKL", (22, 11, 11, 12, 12, 4, 20, 34, 11, 11, 12, 12)):
    ws.column_dimensions[col].width = width
out.save(OUTPUT_PATH)
print(f"Saved: {OUTPUT_PATH}")

import os
import re
import math
import pandas as pd
from collections import Counter
from xml.etree import ElementTree as ET
from openpyxl import load_workbook

FILE_PATH = "label/participants/participant_chat.xlsx"
OUTPUT_PATH = "label/results.xlsx"
EXCLUDE_SHEETS = ["Example", "Summary"]
VALID_ACTIONS = ["Prompt", "Response"]
ACTION_COL = "Action"
OPEN_CODE_COL = "Open Code"

CODE_MAPPING = {
    "Information Seeking": [
        "Requesting direct answer",
        "Requesting information",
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
    if pd.isna(value):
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

    small_code_summary = pd.DataFrame(small_code_rows)

    category_counts = Counter(CODE_TO_CATEGORY[code] for code in all_codes)

    category_rows = []
    for category in CODE_MAPPING:
        count = category_counts.get(category, 0)
        category_rows.append({
            "Category": category,
            "Count": count,
            "Percent": count / total_code_count if total_code_count > 0 else 0,
        })

    category_summary = pd.DataFrame(category_rows)
    return category_summary, small_code_summary, total_code_count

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
        # task_trajectories.py / calculate_color.py); secondary codes are ignored.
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

os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)

with pd.ExcelWriter(OUTPUT_PATH, engine="openpyxl") as writer:
    sheet_name = "Summary"
    start_row = 0

    for title, key in SECTIONS:
        category_summary, code_summary, n_rows = calculate_summary(buckets[key])

        pd.DataFrame({
            f"{title} - {n_rows}": [""]
        }).to_excel(
            writer,
            sheet_name=sheet_name,
            index=False,
            startrow=start_row,
            startcol=0,
        )

        table_start = start_row + 2

        category_summary.to_excel(
            writer,
            sheet_name=sheet_name,
            index=False,
            startrow=table_start,
            startcol=0,
        )

        code_summary.to_excel(
            writer,
            sheet_name=sheet_name,
            index=False,
            startrow=table_start,
            startcol=4,
        )

        section_height = max(len(category_summary), len(code_summary)) + 1
        start_row = table_start + section_height + 2

    ws = writer.book[sheet_name]
    for row in ws.iter_rows():
        for cell in row:
            if cell.column in [3, 8] and isinstance(cell.value, float):
                cell.number_format = "0.00%"

# Complete sheet: participant prompts only, main label vs. all labels (complements Summary)
def sens_sheet():
    rows = []
    for cond_key, cond_name in [("all", "User"), ("reference", "Reference - User"), ("flawed", "Flawed - User")]:
        n_prompts = sum(1 for c in sens_all[cond_key] if any(x in CODE_TO_CATEGORY for x in c))
        n_multi = sum(1 for c in sens_all[cond_key] if sum(x in CODE_TO_CATEGORY for x in c) > 1)
        cat_m, code_m, tot_m = calculate_summary(sens_main[cond_key])
        cat_a, code_a, tot_a = calculate_summary(sens_all[cond_key])
        rows.append((cond_name, n_prompts, n_multi, tot_m, tot_a, cat_m, cat_a, code_m, code_a))
    return rows

with pd.ExcelWriter(OUTPUT_PATH, engine="openpyxl", mode="a", if_sheet_exists="overlay") as writer:
    start = 0
    for cond_name, n_prompts, n_multi, tot_m, tot_a, cat_m, cat_a, code_m, code_a in sens_sheet():
        pd.DataFrame({f"{cond_name} - {n_prompts} (multi-code: {n_multi})": [""]}).to_excel(
            writer, sheet_name="Complete (All Labels)", index=False, startrow=start)
        cats = cat_m[["Category"]].copy()
        cats["Main N"] = cat_m["Count"]; cats["Main %"] = cat_m["Percent"]
        cats["All-label N"] = cat_a["Count"]; cats["All-label %"] = cat_a["Percent"]
        cats = cats[cats["Category"] != "Agent Behavior"]
        cats.loc[len(cats)] = ["Total", tot_m, 1.0, tot_a, 1.0]
        cats.to_excel(writer, sheet_name="Complete (All Labels)", index=False, startrow=start + 2)
        codes = code_m[["Category", "Open Code"]].copy()
        codes["Main N"] = code_m["Count"]; codes["Main %"] = code_m["Percent"]
        codes["All-label N"] = code_a["Count"]; codes["All-label %"] = code_a["Percent"]
        codes = codes[codes["Category"] != "Agent Behavior"]
        codes.loc[len(codes)] = ["Total", "", tot_m, 1.0, tot_a, 1.0]
        codes.to_excel(writer, sheet_name="Complete (All Labels)", index=False, startrow=start + 2, startcol=6)
        start += len(codes) + 5
    ws = writer.book["Complete (All Labels)"]
    for row in ws.iter_rows():
        for cell in row:
            if isinstance(cell.value, float):
                cell.number_format = "0.0%"

print(f"Saved to: {OUTPUT_PATH}")
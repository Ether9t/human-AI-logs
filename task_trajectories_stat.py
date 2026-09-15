from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from collections import defaultdict
from copy import copy

INPUT_FILE  = "label/Trajectory_Analysis.xlsx"
SHEET_NAME  = "Flawed Manual Coding"
OUTPUT_SHEET = "Flawed Statistics"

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


def parse_confidence(value):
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


def write_stat_block(ws, row, label, d, a, c, n, fill=None):
    det_n   = len(d)
    det_yes = sum(d)
    acc_n   = len(a)
    acc_yes = sum(a)
    c_mean  = mean(c)
    c_sd    = sample_sd(c)

    style_cell(ws.cell(row, 1), label, fill=fill, bold=True)
    style_cell(ws.cell(row, 2), n,                                align="center")
    style_cell(ws.cell(row, 3), f"{det_yes}/{det_n}" if det_n else "N/A",   align="center")
    style_cell(ws.cell(row, 4), det_yes / det_n if det_n else None,
               number_format="0.0%", align="center")
    style_cell(ws.cell(row, 5), f"{acc_yes}/{acc_n}" if acc_n else "N/A",   align="center")
    style_cell(ws.cell(row, 6), acc_yes / acc_n if acc_n else None,
               number_format="0.0%", align="center")
    style_cell(ws.cell(row, 7), len(c) if c else None,            align="center")
    style_cell(ws.cell(row, 8), c_mean,  number_format="0.00",    align="center")
    style_cell(ws.cell(row, 9), c_sd,    number_format="0.00",    align="center")
    return row + 1


wb = load_workbook(INPUT_FILE, data_only=True)
ws = wb[SHEET_NAME]

headers = {
    str(cell.value).strip(): cell.column
    for cell in ws[1]
    if cell.value is not None
}

for name in ["Participant", "Position", "Trajectory", "Detection", "Accuracy", "Confidence", "Collapsed Sequence"]:
    if name not in headers:
        raise ValueError(f"Cannot find column: {name}")

traj_stats = defaultdict(lambda: {"N": 0, "detection": [], "accuracy": [], "confidence": []})
overall    = {"N": 0, "detection": [], "accuracy": [], "confidence": []}
sub_stats  = defaultdict(lambda: {"N": 0, "detection": [], "accuracy": [], "confidence": [], "participants": []})
total_focused   = 0
unclassified_fe = []
missing         = []

for row in range(2, ws.max_row + 1):
    participant = ws.cell(row, headers["Participant"]).value
    if participant is None:
        continue

    position       = ws.cell(row, headers["Position"]).value
    trajectory     = ws.cell(row, headers["Trajectory"]).value
    detection_raw  = ws.cell(row, headers["Detection"]).value
    accuracy_raw   = ws.cell(row, headers["Accuracy"]).value
    confidence_raw = ws.cell(row, headers["Confidence"]).value
    sequence_raw   = ws.cell(row, headers["Collapsed Sequence"]).value

    detection  = parse_binary(detection_raw)
    accuracy   = parse_binary(accuracy_raw)
    confidence = parse_confidence(confidence_raw)

    traj_stats[trajectory]["N"] += 1
    overall["N"] += 1

    if detection is not None:
        traj_stats[trajectory]["detection"].append(detection)
        overall["detection"].append(detection)
    else:
        missing.append((participant, position, "Detection", detection_raw))

    if accuracy is not None:
        traj_stats[trajectory]["accuracy"].append(accuracy)
        overall["accuracy"].append(accuracy)
    else:
        missing.append((participant, position, "Accuracy", accuracy_raw))

    if confidence is not None:
        traj_stats[trajectory]["confidence"].append(confidence)
        overall["confidence"].append(confidence)
    else:
        missing.append((participant, position, "Confidence", confidence_raw))

    if str(trajectory).strip() == "Focused Engagement":
        total_focused += 1
        subtype = parse_focused_subtype(sequence_raw)
        if subtype is None:
            unclassified_fe.append((participant, sequence_raw))
        else:
            sub_stats[subtype]["N"] += 1
            sub_stats[subtype]["participants"].append(participant)
            if detection is not None:
                sub_stats[subtype]["detection"].append(detection)
            if accuracy is not None:
                sub_stats[subtype]["accuracy"].append(accuracy)
            if confidence is not None:
                sub_stats[subtype]["confidence"].append(confidence)

if OUTPUT_SHEET in wb.sheetnames:
    del wb[OUTPUT_SHEET]
out_ws = wb.create_sheet(OUTPUT_SHEET)

COLS = [
    "Trajectory / Subtype", "N",
    "Detection (n/N)", "Detection %",
    "Accuracy (n/N)",  "Accuracy %",
    "Confidence N", "Confidence M", "Confidence SD",
]
for col, header in enumerate(COLS, start=1):
    style_header(out_ws.cell(1, col), header)

row = 2

style_cell(out_ws.cell(row, 1), "OVERALL", bold=True, fill=HEADER_FILL)
row = write_stat_block(
    out_ws, row, "Overall",
    overall["detection"], overall["accuracy"], overall["confidence"],
    overall["N"], fill=HEADER_FILL,
)

out_ws.cell(row, 1).value = None
row += 1

style_cell(out_ws.cell(row, 1), "BY TRAJECTORY", bold=True, fill=HEADER_FILL)
for col in range(2, 10):
    out_ws.cell(row, col).fill = copy(HEADER_FILL)
    out_ws.cell(row, col).border = copy(CELL_BORDER)
row += 1

for traj in TRAJECTORY_ORDER:
    s = traj_stats[traj]
    if s["N"] == 0:
        continue
    fill = TRAJECTORY_FILLS.get(traj)
    row = write_stat_block(
        out_ws, row, traj,
        s["detection"], s["accuracy"], s["confidence"],
        s["N"], fill=fill,
    )

out_ws.cell(row, 1).value = None
row += 1

style_cell(out_ws.cell(row, 1), "FOCUSED ENGAGEMENT SUBTYPES", bold=True, fill=HEADER_FILL)
for col in range(2, 10):
    out_ws.cell(row, col).fill = copy(HEADER_FILL)
    out_ws.cell(row, col).border = copy(CELL_BORDER)
row += 1

for subtype in SUBTYPE_ORDER:
    s = sub_stats[subtype]
    if s["N"] == 0:
        continue
    pct  = s["N"] / total_focused * 100 if total_focused else 0
    fill = SUBTYPE_FILLS.get(subtype)
    row  = write_stat_block(
        out_ws, row,
        f"{subtype} ({pct:.1f}% of FE)",
        s["detection"], s["accuracy"], s["confidence"],
        s["N"], fill=fill,
    )

if unclassified_fe:
    out_ws.cell(row, 1).value = None
    row += 1
    style_cell(out_ws.cell(row, 1), "Unclassified Focused Engagement", bold=True)
    row += 1
    for participant, sequence in unclassified_fe:
        style_cell(out_ws.cell(row, 1), f"{participant}: {sequence}")
        row += 1

if missing:
    out_ws.cell(row, 1).value = None
    row += 1
    style_cell(out_ws.cell(row, 1), "MISSING / N/A VALUES", bold=True, fill=ROW_FILLS["yellow"])
    for col in range(2, 10):
        out_ws.cell(row - 1, col).border = copy(CELL_BORDER)
    row += 1
    for participant, position, variable, value in missing:
        style_cell(out_ws.cell(row, 1), f"{participant}, Position {position}: {variable} = {value}")
        row += 1

col_widths = [36, 6, 14, 12, 14, 12, 12, 12, 12]
for col, width in enumerate(col_widths, start=1):
    out_ws.column_dimensions[get_column_letter(col)].width = width
for r in range(1, row):
    out_ws.row_dimensions[r].height = 20
out_ws.freeze_panes = "A2"

wb.save(INPUT_FILE)
print(f"Done — '{OUTPUT_SHEET}' tab written to {INPUT_FILE}")
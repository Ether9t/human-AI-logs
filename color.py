import re
from copy import copy
from openpyxl import load_workbook, Workbook
from openpyxl.styles import PatternFill, Border, Side, Alignment
from openpyxl.utils import get_column_letter

INPUT_FILE = "label/Participant.xlsx"
OUTPUT_FILE = "label/Color.xlsx"

OPEN_CODE_COLUMN = "Open Code"

SKIP_TABS = {"example", "summary"}

CATEGORY_MAP = {
    "requesting direct answer": "YELLOW",
    "requesting information": "YELLOW",

    "requesting clarification": "BLUE",
    "requesting justification": "BLUE",

    "challenging the agent": "ORANGE",
    "proposing an alternative": "ORANGE",

    "requesting re-analysis": "GREEN",
    "requesting result verification": "GREEN",
    "requesting data validation": "GREEN",
    "requesting assumption validation": "GREEN",
}

OUTPUT_FILLS = {
    "YELLOW": PatternFill("solid", fgColor="FCE8A6"),
    "BLUE": PatternFill("solid", fgColor="CFE2F3"),
    "ORANGE": PatternFill("solid", fgColor="F9CB9C"),
    "GREEN": PatternFill("solid", fgColor="D9EAD3"),
}

HEADER_FILL = PatternFill("solid", fgColor="D9E1F2")

THIN_GRAY = Side(style="thin", color="D9D9D9")

CELL_BORDER = Border(
    left=THIN_GRAY,
    right=THIN_GRAY,
    top=THIN_GRAY,
    bottom=THIN_GRAY
)


def normalize_text(value):
    if value is None:
        return ""

    text = str(value).strip().lower()
    text = text.replace("–", "-").replace("—", "-")
    text = re.sub(r"\s+", " ", text)

    return text


def get_first_open_code(value):
    if value is None:
        return ""

    text = str(value).strip()

    if not text:
        return ""

    separators = ["\n", ";", "|", ","]

    positions = []

    for separator in separators:
        pos = text.find(separator)

        if pos != -1:
            positions.append(pos)

    if positions:
        text = text[:min(positions)]

    return text.strip()


def map_open_code_to_category(open_code):
    normalized = normalize_text(open_code)

    return CATEGORY_MAP.get(normalized)


def get_cell_fill_signature(cell):
    fill = cell.fill

    if fill is None or fill.fill_type is None:
        return None

    fg = fill.fgColor

    if fg is None:
        return None

    if fg.type == "rgb":
        rgb = fg.rgb

        if not rgb:
            return None

        rgb = str(rgb).upper()

        if len(rgb) == 8:
            rgb = rgb[-6:]

        return (
            "rgb",
            rgb,
            round(float(fg.tint or 0), 6)
        )

    if fg.type == "theme":
        return (
            "theme",
            fg.theme,
            round(float(fg.tint or 0), 6)
        )

    if fg.type == "indexed":
        return (
            "indexed",
            fg.indexed
        )

    return (
        str(fg.type),
        str(fg.value),
        round(float(fg.tint or 0), 6)
    )


def find_header_row(ws):
    target = normalize_text(OPEN_CODE_COLUMN)

    for row in ws.iter_rows():
        for cell in row:
            if normalize_text(cell.value) == target:
                return cell.row, cell.column

    return None, None


def find_task_color(ws, row_num, open_code_col):
    for col_num in range(1, ws.max_column + 1):

        cell = ws.cell(
            row=row_num,
            column=col_num
        )

        signature = get_cell_fill_signature(cell)

        if signature is not None:
            return signature

    return None


def process_sheet(ws):

    header_row, open_code_col = find_header_row(ws)

    if header_row is None:
        return []

    tasks = []

    current_task = None
    previous_task_color = None

    for row_num in range(
        header_row + 1,
        ws.max_row + 1
    ):

        open_code_value = ws.cell(
            row=row_num,
            column=open_code_col
        ).value

        if open_code_value is None:
            continue

        first_open_code = get_first_open_code(
            open_code_value
        )

        if not first_open_code:
            continue

        category = map_open_code_to_category(
            first_open_code
        )

        task_color = find_task_color(
            ws,
            row_num,
            open_code_col
        )

        if task_color is None:

            if current_task is None:
                continue

            task_color = previous_task_color

        if (
            current_task is None
            or task_color != previous_task_color
        ):

            current_task = {
                "tab": ws.title,
                "steps": []
            }

            tasks.append(current_task)

            previous_task_color = task_color

        if category is not None:
            current_task["steps"].append(
                category
            )

    return tasks


def create_output(all_tasks):

    wb_out = Workbook()

    ws_out = wb_out.active
    ws_out.title = "Trajectories"

    max_steps = max(
        (
            len(task["steps"])
            for task in all_tasks
        ),
        default=0
    )

    ws_out.cell(
        row=1,
        column=1,
        value="Tab"
    )

    for step in range(1, max_steps + 1):

        ws_out.cell(
            row=1,
            column=step + 1,
            value=f"Step {step}"
        )

    for cell in ws_out[1]:

        cell.fill = copy(HEADER_FILL)

        cell.alignment = Alignment(
            horizontal="center",
            vertical="center"
        )

        cell.border = copy(CELL_BORDER)

    for output_row, task in enumerate(
        all_tasks,
        start=2
    ):

        tab_cell = ws_out.cell(
            row=output_row,
            column=1,
            value=task["tab"]
        )

        tab_cell.border = copy(CELL_BORDER)

        for step_index, category in enumerate(
            task["steps"],
            start=2
        ):

            cell = ws_out.cell(
                row=output_row,
                column=step_index
            )

            cell.value = None

            cell.fill = copy(
                OUTPUT_FILLS[category]
            )

            cell.border = copy(CELL_BORDER)

    ws_out.column_dimensions["A"].width = 22

    for col_num in range(
        2,
        max_steps + 2
    ):

        ws_out.column_dimensions[
            get_column_letter(col_num)
        ].width = 10

    for row_num in range(
        2,
        ws_out.max_row + 1
    ):

        ws_out.row_dimensions[
            row_num
        ].height = 24

    ws_out.freeze_panes = "B2"

    return wb_out

def merge_consecutive_colors(wb_out):
    source_ws = wb_out["Trajectories"]

    if "Merged Trajectories" in wb_out.sheetnames:
        del wb_out["Merged Trajectories"]

    merged_ws = wb_out.create_sheet("Merged Trajectories")

    merged_ws.cell(row=1, column=1, value="Tab")
    merged_ws.cell(row=1, column=1).fill = copy(HEADER_FILL)
    merged_ws.cell(row=1, column=1).border = copy(CELL_BORDER)
    merged_ws.cell(row=1, column=1).alignment = Alignment(
        horizontal="center",
        vertical="center"
    )

    all_merged_rows = []
    max_merged_steps = 0

    for row_num in range(2, source_ws.max_row + 1):
        tab_name = source_ws.cell(row=row_num, column=1).value

        merged_colors = []
        previous_color = None

        for col_num in range(2, source_ws.max_column + 1):
            cell = source_ws.cell(row=row_num, column=col_num)

            if cell.fill is None or cell.fill.fill_type is None:
                continue

            fg = cell.fill.fgColor

            if fg.type == "rgb":
                color_signature = ("rgb", fg.rgb)
            elif fg.type == "theme":
                color_signature = ("theme", fg.theme, fg.tint)
            elif fg.type == "indexed":
                color_signature = ("indexed", fg.indexed)
            else:
                color_signature = (fg.type, fg.value)

            if color_signature != previous_color:
                merged_colors.append(copy(cell.fill))
                previous_color = color_signature

        all_merged_rows.append((tab_name, merged_colors))
        max_merged_steps = max(max_merged_steps, len(merged_colors))

    for step in range(1, max_merged_steps + 1):
        cell = merged_ws.cell(
            row=1,
            column=step + 1,
            value=f"Step {step}"
        )
        cell.fill = copy(HEADER_FILL)
        cell.border = copy(CELL_BORDER)
        cell.alignment = Alignment(
            horizontal="center",
            vertical="center"
        )

    for output_row, (tab_name, merged_colors) in enumerate(
        all_merged_rows,
        start=2
    ):
        tab_cell = merged_ws.cell(
            row=output_row,
            column=1,
            value=tab_name
        )
        tab_cell.border = copy(CELL_BORDER)

        for step_index, fill in enumerate(
            merged_colors,
            start=2
        ):
            cell = merged_ws.cell(
                row=output_row,
                column=step_index
            )
            cell.fill = copy(fill)
            cell.border = copy(CELL_BORDER)

    merged_ws.column_dimensions["A"].width = 22

    for col_num in range(2, max_merged_steps + 2):
        merged_ws.column_dimensions[
            get_column_letter(col_num)
        ].width = 10

    for row_num in range(2, merged_ws.max_row + 1):
        merged_ws.row_dimensions[row_num].height = 24

    merged_ws.freeze_panes = "B2"

def merge_identical_step_sequences(wb_out):
    source_ws = wb_out["Merged Trajectories"]

    if "Unique Trajectories" in wb_out.sheetnames:
        del wb_out["Unique Trajectories"]

    unique_ws = wb_out.create_sheet("Unique Trajectories")

    grouped = {}

    for row_num in range(2, source_ws.max_row + 1):
        tab_name = source_ws.cell(row=row_num, column=1).value

        sequence = []

        for col_num in range(2, source_ws.max_column + 1):
            cell = source_ws.cell(row=row_num, column=col_num)

            if cell.fill is None or cell.fill.fill_type is None:
                continue

            fg = cell.fill.fgColor

            if fg.type == "rgb":
                signature = (
                    "rgb",
                    str(fg.rgb).upper()
                )

            elif fg.type == "theme":
                signature = (
                    "theme",
                    fg.theme,
                    round(float(fg.tint or 0), 6)
                )

            elif fg.type == "indexed":
                signature = (
                    "indexed",
                    fg.indexed
                )

            else:
                signature = (
                    str(fg.type),
                    str(fg.value)
                )

            sequence.append(
                (
                    signature,
                    copy(cell.fill)
                )
            )

        if not sequence:
            continue

        sequence_key = tuple(
            item[0]
            for item in sequence
        )

        if sequence_key not in grouped:
            grouped[sequence_key] = {
                "tabs": [],
                "fills": [
                    copy(item[1])
                    for item in sequence
                ]
            }

        grouped[sequence_key]["tabs"].append(
            str(tab_name)
        )

    max_steps = max(
        (
            len(item["fills"])
            for item in grouped.values()
        ),
        default=0
    )

    tab_header = unique_ws.cell(
        row=1,
        column=1,
        value="Tab"
    )

    tab_header.fill = copy(HEADER_FILL)
    tab_header.border = copy(CELL_BORDER)
    tab_header.alignment = Alignment(
        horizontal="center",
        vertical="center"
    )

    for step in range(1, max_steps + 1):
        cell = unique_ws.cell(
            row=1,
            column=step + 1,
            value=f"Step {step}"
        )

        cell.fill = copy(HEADER_FILL)
        cell.border = copy(CELL_BORDER)
        cell.alignment = Alignment(
            horizontal="center",
            vertical="center"
        )

    for output_row, item in enumerate(
        grouped.values(),
        start=2
    ):
        tab_cell = unique_ws.cell(
            row=output_row,
            column=1,
            value=", ".join(item["tabs"])
        )

        tab_cell.border = copy(CELL_BORDER)
        tab_cell.alignment = Alignment(
            vertical="center",
            wrap_text=True
        )

        for step_index, fill in enumerate(
            item["fills"],
            start=2
        ):
            cell = unique_ws.cell(
                row=output_row,
                column=step_index
            )

            cell.fill = copy(fill)
            cell.border = copy(CELL_BORDER)

    unique_ws.column_dimensions["A"].width = 35

    for col_num in range(
        2,
        max_steps + 2
    ):
        unique_ws.column_dimensions[
            get_column_letter(col_num)
        ].width = 10

    for row_num in range(
        2,
        unique_ws.max_row + 1
    ):
        unique_ws.row_dimensions[
            row_num
        ].height = 30

    unique_ws.freeze_panes = "B2"

def merge_identical_raw_sequences(wb_out):
    source_ws = wb_out["Trajectories"]

    if "Unique Raw Trajectories" in wb_out.sheetnames:
        del wb_out["Unique Raw Trajectories"]

    unique_ws = wb_out.create_sheet(
        "Unique Raw Trajectories",
        index=1
    )

    grouped = {}

    for row_num in range(2, source_ws.max_row + 1):
        tab_name = source_ws.cell(
            row=row_num,
            column=1
        ).value

        sequence = []

        for col_num in range(
            2,
            source_ws.max_column + 1
        ):
            cell = source_ws.cell(
                row=row_num,
                column=col_num
            )

            if (
                cell.fill is None
                or cell.fill.fill_type is None
            ):
                continue

            fg = cell.fill.fgColor

            if fg.type == "rgb":
                signature = (
                    "rgb",
                    str(fg.rgb).upper()
                )

            elif fg.type == "theme":
                signature = (
                    "theme",
                    fg.theme,
                    round(float(fg.tint or 0), 6)
                )

            elif fg.type == "indexed":
                signature = (
                    "indexed",
                    fg.indexed
                )

            else:
                signature = (
                    str(fg.type),
                    str(fg.value)
                )

            sequence.append(
                (
                    signature,
                    copy(cell.fill)
                )
            )

        if not sequence:
            continue

        sequence_key = tuple(
            item[0]
            for item in sequence
        )

        if sequence_key not in grouped:
            grouped[sequence_key] = {
                "tabs": [],
                "fills": [
                    copy(item[1])
                    for item in sequence
                ]
            }

        grouped[sequence_key]["tabs"].append(
            str(tab_name)
        )

    max_steps = max(
        (
            len(item["fills"])
            for item in grouped.values()
        ),
        default=0
    )

    tab_header = unique_ws.cell(
        row=1,
        column=1,
        value="Tab"
    )

    tab_header.fill = copy(HEADER_FILL)
    tab_header.border = copy(CELL_BORDER)
    tab_header.alignment = Alignment(
        horizontal="center",
        vertical="center"
    )

    for step in range(
        1,
        max_steps + 1
    ):
        cell = unique_ws.cell(
            row=1,
            column=step + 1,
            value=f"Step {step}"
        )

        cell.fill = copy(HEADER_FILL)
        cell.border = copy(CELL_BORDER)
        cell.alignment = Alignment(
            horizontal="center",
            vertical="center"
        )

    for output_row, item in enumerate(
        grouped.values(),
        start=2
    ):
        tab_cell = unique_ws.cell(
            row=output_row,
            column=1,
            value=", ".join(item["tabs"])
        )

        tab_cell.border = copy(CELL_BORDER)
        tab_cell.alignment = Alignment(
            vertical="center",
            wrap_text=True
        )

        for step_index, fill in enumerate(
            item["fills"],
            start=2
        ):
            cell = unique_ws.cell(
                row=output_row,
                column=step_index
            )

            cell.fill = copy(fill)
            cell.border = copy(CELL_BORDER)

    unique_ws.column_dimensions["A"].width = 50

    for col_num in range(
        2,
        max_steps + 2
    ):
        unique_ws.column_dimensions[
            get_column_letter(col_num)
        ].width = 10

    for row_num in range(
        2,
        unique_ws.max_row + 1
    ):
        unique_ws.row_dimensions[
            row_num
        ].height = 30

    unique_ws.freeze_panes = "B2"


if __name__ == "__main__":
    wb = load_workbook(INPUT_FILE)

    all_tasks = []

    for ws in wb.worksheets:

        if normalize_text(ws.title) in SKIP_TABS:
            continue

        tasks = process_sheet(ws)
        all_tasks.extend(tasks)

    wb_out = create_output(all_tasks)

    merge_identical_raw_sequences(wb_out)

    merge_consecutive_colors(wb_out)

    merge_identical_step_sequences(wb_out)

    wb_out.save(OUTPUT_FILE)

    print(f"Saved: {OUTPUT_FILE}")
    print(f"Total task rows: {len(all_tasks)}")

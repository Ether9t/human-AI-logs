import os
import json
import re
import math
import boto3
import pandas as pd

from openpyxl import load_workbook
from openpyxl.styles import Alignment
from openpyxl.styles.colors import COLOR_INDEX


FILE_PATH = "label/participants/participant_chat.xlsx"
OUTPUT_PATH = "label/trajectory_check.xlsx"

EXCLUDE_SHEETS = [
    "Example",
    "Summary"
]

ACTION_COL = "Action"
INPUT_COL = "Input"
OUTPUT_COL = "Output"

VALID_ACTIONS = [
    "Prompt",
    "Response"
]

REGION = "us-east-1"
MODEL_ID = "us.anthropic.claude-sonnet-5"


TRAJECTORY_PROMPT = """
You are classifying trajectories of how a user oversees AI-agent-generated analytical work.

Choose ONLY from the trajectory labels below.

# Trajectories of Overseeing Agent Work

Choose only from the trajectory labels below.

## 1. Reliance-Oriented Oversight

### Answer-seeking reliance
The user asks the AI for an answer or information and accepts the response **without independently evaluating or verifying it**.

Key signal:
- The user mainly seeks an answer.
- The user does not substantially investigate the result.
- The user proceeds based on the AI's response.

### Verification-seeking reliance
The user asks the AI to **verify or re-check an existing result**, but treats the AI's verification as sufficient evidence.

Key signal:
- The user does attempt verification.
- However, the verification is delegated back to the AI.
- The underlying issue is not independently examined.

---

## 2. Issue-Directed Oversight

### Agent-guided investigation
The **AI first identifies or surfaces the relevant issue**, and the user follows the AI's lead to investigate and successfully resolve it.

Key signal:
- AI surfaces the issue first.
- User follows up on that issue.
- The issue is successfully resolved.

### Issue-directed investigation
The **user independently identifies or explicitly raises the relevant issue** and actively investigates it with support from the AI.

Key signal:
- User surfaces the issue first.
- User actively pursues the issue.
- The issue is successfully resolved.

---

## 3. Misdirected Oversight

### Concern abandonment
A relevant issue is surfaced, but the user does not adequately pursue or resolve it and ultimately proceeds without resolving the concern.

Key signal:
- A meaningful concern appears.
- The concern is not fully investigated or resolved.
- The user moves on anyway.

### Misdirected investigation
The user conducts substantive investigation, but the investigation focuses on a **secondary or non-target issue** while the more relevant issue remains unresolved.

Key signal:
- There is real investigative effort.
- The effort is directed at the wrong issue.
- The important issue remains unresolved or the final conclusion remains incorrect.

---

## 4. Exploratory Oversight

### Analytical refinement
The user further examines, extends, or modifies an analysis that does not appear to contain the relevant issue, pursuing additional methodological concerns or robustness checks.

Key signal:
- The user goes beyond the existing analysis.
- The additional work is exploratory or methodological.
- The interaction is not primarily about resolving a surfaced error.

### Ambiguity delegation
The user recognizes an unresolved ambiguity or analytical choice but delegates the final judgment or operationalization to the AI.

Key signal:
- The user notices that multiple interpretations or choices are possible.
- The user asks the AI to decide which one to use.
- The final analytical choice is delegated to the AI.

---

# Classification Task

Read the entire interaction and select the **two most likely trajectories**.

1. Read the entire interaction before classifying the trajectory.

2. Classify the overall trajectory of oversight, not individual turns.

3. Return valid JSON only.

Return valid JSON only:

{
  "first_choice": {
    "trajectory": "trajectory label",
    "reason": "brief explanation"
  },
  "second_choice": {
    "trajectory": "trajectory label",
    "reason": "brief explanation"
  }
}
"""


def clean_text(value):
    if value is None:
        return ""

    try:
        if pd.isna(value):
            return ""
    except Exception:
        pass

    return str(value).strip()


def truncate_excel_text(value, max_length=32700):
    value = clean_text(value)

    if len(value) <= max_length:
        return value

    return value[:max_length] + "\n\n[TRUNCATED FOR EXCEL]"

TASK_COLORS = {
    "orange": (245, 230, 208),
    "yellow": (251, 242, 208),
    "green": (221, 233, 213),
    "blue": (206, 218, 245),
}
def rgb_to_name(rgb):
    if not rgb:
        return "no_fill"

    rgb = str(rgb).upper()

    if len(rgb) == 8:
        rgb = rgb[-6:]

    if len(rgb) != 6:
        return f"rgb_{rgb.lower()}"

    try:
        current_rgb = (
            int(rgb[0:2], 16),
            int(rgb[2:4], 16),
            int(rgb[4:6], 16)
        )
    except Exception:
        return f"rgb_{rgb.lower()}"

    task_colors = {
        "orange": (245, 230, 208),
        "yellow": (251, 242, 208),
        "green": (221, 233, 213),
        "blue": (206, 218, 245)
    }

    best_name = None
    best_distance = float("inf")

    for name, target_rgb in task_colors.items():
        distance = math.sqrt(
            (current_rgb[0] - target_rgb[0]) ** 2
            + (current_rgb[1] - target_rgb[1]) ** 2
            + (current_rgb[2] - target_rgb[2]) ** 2
        )

        if distance < best_distance:
            best_distance = distance
            best_name = name

    return best_name


def get_color_info(cell):
    fill = cell.fill

    if fill is None or fill.fill_type is None:
        return {
            "raw": "NO_FILL",
            "name": "no_fill"
        }

    color = fill.fgColor

    if color.type == "rgb":
        raw_rgb = str(color.rgb).upper()

        return {
            "raw": f"RGB_{raw_rgb}",
            "name": rgb_to_name(raw_rgb)
        }

    if color.type == "indexed":
        raw = f"INDEXED_{color.indexed}"

        try:
            indexed_rgb = COLOR_INDEX[color.indexed]
            name = rgb_to_name(indexed_rgb)
        except Exception:
            name = raw.lower()

        return {
            "raw": raw,
            "name": name
        }

    if color.type == "theme":
        tint = color.tint if color.tint is not None else 0

        return {
            "raw": f"THEME_{color.theme}_{tint}",
            "name": f"theme_{color.theme}"
        }

    return {
        "raw": "NO_FILL",
        "name": "no_fill"
    }


def get_row_color(ws, row_num, col_num):
    return get_color_info(
        ws.cell(
            row=row_num,
            column=col_num
        )
    )


def extract_json(text):
    text = text.strip()

    if text.startswith("```"):
        text = re.sub(
            r"^```(?:json)?",
            "",
            text
        ).strip()

        text = re.sub(
            r"```$",
            "",
            text
        ).strip()

    start = text.find("{")
    end = text.rfind("}")

    if start == -1 or end == -1:
        raise ValueError(
            f"No JSON object found:\n{text}"
        )

    return json.loads(
        text[start:end + 1]
    )


def build_interaction_text(block_df):
    lines = []

    for _, row in block_df.iterrows():
        action = clean_text(
            row.get(
                ACTION_COL,
                ""
            )
        )

        if action == "Prompt":
            text = clean_text(
                row.get(
                    INPUT_COL,
                    ""
                )
            )

            role = "USER"

        elif action == "Response":
            text = clean_text(
                row.get(
                    OUTPUT_COL,
                    ""
                )
            )

            role = "AGENT"

        else:
            continue

        if not text:
            continue

        lines.append(
            f"{role}:\n{text}"
        )

    return "\n\n---\n\n".join(lines)


def classify_trajectory(
    client,
    block_df,
    interaction_name
):
    interaction_text = build_interaction_text(
        block_df
    )

    prompt = f"""
{TRAJECTORY_PROMPT}

INTERACTION ID:
{interaction_name}

INTERACTION:

{interaction_text}
"""

    response = client.converse(
        modelId=MODEL_ID,

        system=[
            {
                "text": (
                    "You are a conservative qualitative researcher "
                    "classifying Human-AI oversight trajectories. "
                    "Return valid JSON only."
                )
            }
        ],

        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "text": prompt
                    }
                ]
            }
        ],

        inferenceConfig={
            "maxTokens": 2500
        }
    )

    content_blocks = (
        response[
            "output"
        ][
            "message"
        ][
            "content"
        ]
    )

    text_parts = []

    for block in content_blocks:
        if (
            isinstance(block, dict)
            and "text" in block
        ):
            text_parts.append(
                block["text"]
            )

    if not text_parts:
        return {
            "parsed": None,
            "raw_text": json.dumps(
                content_blocks,
                ensure_ascii=False,
                default=str
            ),
            "parse_error": (
                "No text content found in Bedrock response."
            )
        }

    text = "\n".join(
        text_parts
    )

    try:
        parsed = extract_json(
            text
        )

        parse_error = ""

    except Exception as e:
        parsed = None

        parse_error = (
            f"{type(e).__name__}: {e}"
        )

    return {
        "parsed": parsed,
        "raw_text": text,
        "parse_error": parse_error
    }


if not os.environ.get(
    "AWS_BEARER_TOKEN_BEDROCK"
):
    raise RuntimeError(
        "AWS_BEARER_TOKEN_BEDROCK is not set."
    )


client = boto3.client(
    "bedrock-runtime",
    region_name=REGION
)


wb = load_workbook(
    FILE_PATH,
    data_only=False
)


results = []
raw_responses = []

processed_sheets = 0
skipped_sheets = 0
total_interactions = 0
successful_interactions = 0
parse_failed_interactions = 0
api_failed_interactions = 0


for sheet_name in wb.sheetnames:

    if sheet_name in EXCLUDE_SHEETS:
        continue

    ws = wb[
        sheet_name
    ]

    header_map = {}

    for cell in ws[1]:

        if cell.value is not None:
            header_map[
                str(
                    cell.value
                ).strip()
            ] = cell.column

    required_cols = [
        ACTION_COL,
        INPUT_COL,
        OUTPUT_COL
    ]

    if not all(
        col in header_map
        for col in required_cols
    ):
        skipped_sheets += 1

        missing_cols = [
            col
            for col in required_cols
            if col not in header_map
        ]

        print(
            f"{sheet_name} | "
            f"SKIPPED | "
            f"missing columns: {missing_cols}"
        )

        continue

    action_col_num = header_map[
        ACTION_COL
    ]

    rows = []

    current_segment = 0
    previous_physical_color = None

    for row_num in range(
        2,
        ws.max_row + 1
    ):
        color_info = get_row_color(
            ws,
            row_num,
            action_col_num
        )

        raw_color = color_info["raw"]
        color_name = color_info["name"]

        if raw_color != previous_physical_color:
            current_segment += 1
            previous_physical_color = raw_color

        action = clean_text(
            ws.cell(
                row=row_num,
                column=action_col_num
            ).value
        )

        if action not in VALID_ACTIONS:
            continue

        row_data = {
            "Excel Row": row_num,
            "Sheet": sheet_name,
            "BG Raw": raw_color,
            "BG Color": color_name,
            "Segment": current_segment
        }

        for (
            col_name,
            col_num
        ) in header_map.items():

            row_data[
                col_name
            ] = ws.cell(
                row=row_num,
                column=col_num
            ).value

        rows.append(
            row_data
        )

    if not rows:
        skipped_sheets += 1

        print(
            f"{sheet_name} | "
            f"SKIPPED | "
            f"no Prompt/Response rows"
        )

        continue

    processed_sheets += 1

    df = pd.DataFrame(
        rows
    )

    for (
        segment,
        block_df
    ) in df.groupby(
        "Segment",
        sort=False
    ):

        total_interactions += 1

        color_name = clean_text(
            block_df[
                "BG Color"
            ].iloc[0]
        )

        interaction_name = (
            f"{sheet_name}[{color_name}]"
        )

        first_excel_row = int(
            block_df[
                "Excel Row"
            ].min()
        )

        last_excel_row = int(
            block_df[
                "Excel Row"
            ].max()
        )

        try:
            response_data = classify_trajectory(
                client,
                block_df,
                interaction_name
            )

        except Exception as e:
            api_failed_interactions += 1

            error_text = (
                f"{type(e).__name__}: {e}"
            )

            raw_responses.append({
                "Interaction": interaction_name,
                "Participant / Sheet": sheet_name,
                "Color": color_name,
                "First Excel Row": first_excel_row,
                "Last Excel Row": last_excel_row,
                "Status": "API ERROR",
                "Raw Response": "",
                "Error": error_text
            })

            print(
                f"{interaction_name} | "
                f"API ERROR | "
                f"{error_text}"
            )

            continue

        raw_text = response_data[
            "raw_text"
        ]

        parse_error = response_data[
            "parse_error"
        ]

        classification = response_data[
            "parsed"
        ]

        if classification is None:
            parse_failed_interactions += 1

            raw_responses.append({
                "Interaction": interaction_name,
                "Participant / Sheet": sheet_name,
                "Color": color_name,
                "First Excel Row": first_excel_row,
                "Last Excel Row": last_excel_row,
                "Status": "PARSE ERROR",
                "Raw Response": truncate_excel_text(
                    raw_text
                ),
                "Error": truncate_excel_text(
                    parse_error
                )
            })

            print(
                f"{interaction_name} | "
                f"PARSE ERROR"
            )

            continue

        successful_interactions += 1

        raw_responses.append({
            "Interaction": interaction_name,
            "Participant / Sheet": sheet_name,
            "Color": color_name,
            "First Excel Row": first_excel_row,
            "Last Excel Row": last_excel_row,
            "Status": "OK",
            "Raw Response": truncate_excel_text(
                raw_text
            ),
            "Error": ""
        })

        first_choice = classification.get(
            "first_choice",
            {}
        )

        second_choice = classification.get(
            "second_choice",
            {}
        )

        first_trajectory = clean_text(
            first_choice.get(
                "trajectory",
                ""
            )
        )

        first_reason = clean_text(
            first_choice.get(
                "reason",
                ""
            )
        )

        second_trajectory = clean_text(
            second_choice.get(
                "trajectory",
                ""
            )
        )

        second_reason = clean_text(
            second_choice.get(
                "reason",
                ""
            )
        )

        results.append({
            "Interaction": interaction_name,
            "Participant / Sheet": sheet_name,
            "Color": color_name,
            "First Excel Row": first_excel_row,
            "Last Excel Row": last_excel_row,
            "First Choice": first_trajectory,
            "First Reason": truncate_excel_text(
                first_reason
            ),
            "Second Choice": second_trajectory,
            "Second Reason": truncate_excel_text(
                second_reason
            )
        })

        print(
            f"{interaction_name} | "
            f"OK | "
            f"1: {first_trajectory} | "
            f"2: {second_trajectory}"
        )


result_df = pd.DataFrame(
    results,
    columns=[
        "Interaction",
        "Participant / Sheet",
        "Color",
        "First Excel Row",
        "Last Excel Row",
        "First Choice",
        "First Reason",
        "Second Choice",
        "Second Reason"
    ]
)


raw_df = pd.DataFrame(
    raw_responses,
    columns=[
        "Interaction",
        "Participant / Sheet",
        "Color",
        "First Excel Row",
        "Last Excel Row",
        "Status",
        "Raw Response",
        "Error"
    ]
)


output_dir = os.path.dirname(
    OUTPUT_PATH
)

if output_dir:
    os.makedirs(
        output_dir,
        exist_ok=True
    )


try:

    with pd.ExcelWriter(
        OUTPUT_PATH,
        engine="openpyxl"
    ) as writer:

        result_df.to_excel(
            writer,
            sheet_name="Trajectory Results",
            index=False
        )

        result_ws = writer.book[
            "Trajectory Results"
        ]

        result_widths = {
            "A": 28,
            "B": 20,
            "C": 14,
            "D": 16,
            "E": 16,
            "F": 30,
            "G": 80,
            "H": 30,
            "I": 80
        }

        for (
            col,
            width
        ) in result_widths.items():

            result_ws.column_dimensions[
                col
            ].width = width

        for row in result_ws.iter_rows():

            for cell in row:

                cell.alignment = Alignment(
                    vertical="top",
                    wrap_text=True
                )

        raw_df.to_excel(
            writer,
            sheet_name="Raw Responses",
            index=False
        )

        raw_ws = writer.book[
            "Raw Responses"
        ]

        raw_widths = {
            "A": 28,
            "B": 20,
            "C": 14,
            "D": 16,
            "E": 16,
            "F": 15,
            "G": 100,
            "H": 80
        }

        for (
            col,
            width
        ) in raw_widths.items():

            raw_ws.column_dimensions[
                col
            ].width = width

        for row in raw_ws.iter_rows():

            for cell in row:

                cell.alignment = Alignment(
                    vertical="top",
                    wrap_text=True
                )


except PermissionError:

    print(
        f"\nERROR: Cannot write to "
        f"{OUTPUT_PATH}"
    )

    print(
        "Close trajectory_check.xlsx "
        "in Excel and run the script again."
    )

    raise


print(
    f"\nSaved to: "
    f"{OUTPUT_PATH}"
)

print(
    f"Processed sheets: "
    f"{processed_sheets}"
)

print(
    f"Skipped sheets: "
    f"{skipped_sheets}"
)

print(
    f"Total interactions: "
    f"{total_interactions}"
)

print(
    f"Successfully classified: "
    f"{successful_interactions}"
)

print(
    f"Parse failures: "
    f"{parse_failed_interactions}"
)

print(
    f"API failures: "
    f"{api_failed_interactions}"
)
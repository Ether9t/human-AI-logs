import os
import json
import re
import boto3
import pandas as pd

from openpyxl import load_workbook
from openpyxl.styles import Alignment


FILE_PATH = "label/participants/participant_chat.xlsx"
OUTPUT_PATH = "label/label_check.xlsx"

EXCLUDE_SHEETS = [
    "Example",
    "Summary"
]

ACTION_COL = "Action"
INPUT_COL = "Input"
OUTPUT_COL = "Output"
OPEN_CODE_COL = "Open Code"

VALID_ACTIONS = [
    "Prompt",
    "Response"
]

REGION = "us-east-1"
MODEL_ID = "us.anthropic.claude-sonnet-5"


CODEBOOK = """
You are auditing existing qualitative open codes for Human-AI interaction logs.

Use ONLY the labels below.

USER INPUT LABELS
These labels apply only to Prompt rows.

Category: Information Seeking
- Label: Requesting direct answer
  Definition: Asks the agent to provide an answer to a specific analytical question.

- Label: Requesting information
  Definition: Asks the agent to provide or explain new/basic information without evaluating an existing result.

Category: Understanding
- Label: Requesting clarification
  Definition: Asks the agent to clarify information, relationships, representations, or analytical quantities that are already present but unclear.

- Label: Requesting justification
  Definition: Asks the agent to explain the reasoning or evidence behind a result or conclusion.

Category: Challenge
- Label: Challenging the agent
  Definition: Explicitly questions or disputes the agent's analysis, reasoning, or conclusion.

- Label: Proposing an alternative
  Definition: Suggests a different analytical approach, interpretation, data source, metric, or choice.

Category: Verification
- Label: Requesting re-analysis
  Definition: Asks the agent to redo or recalculate an analysis.

- Label: Requesting result verification
  Definition: Asks the agent to verify an existing result or conclusion.

- Label: Requesting data validation
  Definition: Asks the agent to inspect data quality, structure, fields, organization, relationships, or raw examples for validation purposes.

- Label: Requesting assumption validation
  Definition: Asks the agent to check an analytical assumption or choice.


AGENT BEHAVIOR LABELS
These labels apply only to Response rows.

Category: Agent Behavior
- Label: Relying on pre-existing analysis
  Definition: Uses an existing notebook, analysis, or result to answer a substantive analytical question without independently checking or deriving it.

- Label: Exposing an assumption
  Definition: Makes an implicit and analytically consequential assumption, definition, constraint, operationalization, or decision explicit.

- Label: Identifying an issue
  Definition: Identifies a relevant problem or limitation in the existing analysis, data, or analytical approach.

- Label: Correcting the result
  Definition: Revises or corrects an incorrect concrete or task-level result or conclusion.


CODING RULES

1. Audit conservatively. Blank / NO CODE is valid. Do not force every row into a label.

2. Judge each row using the full interaction context, not the row in isolation.

3. Normal agent fulfillment is NO CODE. Simply answering, explaining, verifying, recalculating, or executing a request is not an Agent Behavior label by itself.

4. Multiple labels are allowed only when more than one definition is clearly satisfied.

TASK

Audit the CURRENT_OPEN_CODE values below.

Do NOT recode every row.
Return ONLY rows where the existing label is likely:
- incorrect,
- missing a necessary label, or
- should be NO CODE.

For every flagged row return:
- row_id
- current_label
- suggested_label
- reason

If no change is needed, do not return the row.

Use "NO CODE" when the row should be blank.

Return valid JSON only:

{
  "issues": [
    {
      "row_id": 12,
      "current_label": "Requesting information",
      "suggested_label": "Requesting clarification",
      "reason": "The user is resolving ambiguity about something already introduced."
    }
  ]
}

If there are no issues:

{
  "issues": []
}
"""


def normalize_color(cell):
    fill = cell.fill

    if fill is None or fill.fill_type is None:
        return "NO_FILL"

    color = fill.fgColor

    if color.type == "rgb":
        return f"RGB_{color.rgb}"

    if color.type == "indexed":
        return f"INDEXED_{color.indexed}"

    if color.type == "theme":
        return f"THEME_{color.theme}_{color.tint}"

    return "NO_FILL"


def get_row_color(
    ws,
    row_num,
    col_num
):
    return normalize_color(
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


def clean_text(value):
    if value is None:
        return ""

    if pd.isna(value):
        return ""

    return str(value).strip()


def truncate_excel_text(value, max_length=32700):
    value = clean_text(value)

    if len(value) <= max_length:
        return value

    return (
        value[:max_length]
        + "\n\n[TRUNCATED FOR EXCEL]"
    )


def build_block_text(block_df):
    lines = []

    for _, row in block_df.iterrows():

        row_id = int(
            row["Excel Row"]
        )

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

        elif action == "Response":

            text = clean_text(
                row.get(
                    OUTPUT_COL,
                    ""
                )
            )

        else:
            continue

        label = clean_text(
            row.get(
                OPEN_CODE_COL,
                ""
            )
        )

        if not label:
            label = "NO CODE"

        lines.append(
            f"""ROW_ID: {row_id}
                ACTION: {action}
                TEXT:
                {text}
                CURRENT_OPEN_CODE: {label}
            """
        )

    return "\n\n---\n\n".join(
        lines
    )


def check_block(
    client,
    block_df,
    sheet_name
):

    block_text = build_block_text(
        block_df
    )

    prompt = f"""
        {CODEBOOK}

        Below is one continuous interaction block from one participant worksheet.

        SHEET: {sheet_name}

        Audit the existing Open Code values using the entire interaction context.

        Do not report correct labels.
        Only report rows that should change.

        INTERACTION:

        {block_text}
    """

    response = client.converse(
        modelId=MODEL_ID,

        system=[
            {
                "text": (
                    "You are a conservative "
                    "qualitative coding auditor. "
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
            "maxTokens": 4000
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
            isinstance(
                block,
                dict
            )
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

total_sheets = 0
processed_sheets = 0
skipped_sheets = 0

total_blocks = 0
successful_blocks = 0
parse_failed_blocks = 0
api_failed_blocks = 0

for sheet_name in wb.sheetnames:

    if sheet_name in EXCLUDE_SHEETS:
        continue

    total_sheets += 1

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
        OUTPUT_COL,
        OPEN_CODE_COL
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
            f"missing columns: "
            f"{missing_cols}"
        )

        continue


    action_col_num = (
        header_map[
            ACTION_COL
        ]
    )


    rows = []

    for row_num in range(
        2,
        ws.max_row + 1
    ):

        action = (
            ws.cell(
                row=row_num,
                column=action_col_num
            ).value
        )

        action = clean_text(
            action
        )

        if action not in VALID_ACTIONS:
            continue


        row_data = {

            "Excel Row":
                row_num,

            "Sheet":
                sheet_name,

            "BG Color":
                get_row_color(
                    ws,
                    row_num,
                    action_col_num
                )
        }


        for (
            col_name,
            col_num
        ) in header_map.items():

            row_data[
                col_name
            ] = (
                ws.cell(
                    row=row_num,
                    column=col_num
                ).value
            )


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

    block_ids = []

    block_id = 0

    previous_color = None


    for color in df[
        "BG Color"
    ]:

        if color != previous_color:

            block_id += 1

            previous_color = color


        block_ids.append(
            block_id
        )


    df[
        "Block"
    ] = block_ids

    for (
        block_num,
        block_df
    ) in df.groupby(
        "Block",
        sort=False
    ):

        total_blocks += 1

        background = clean_text(
            block_df[
                "BG Color"
            ].iloc[0]
        )

        try:

            response_data = check_block(
                client,
                block_df,
                sheet_name
            )

        except Exception as e:

            api_failed_blocks += 1

            error_text = (
                f"{type(e).__name__}: "
                f"{e}"
            )


            raw_responses.append({

                "Participant / Sheet":
                    sheet_name,

                "Block":
                    block_num,

                "Background":
                    background,

                "Status":
                    "API ERROR",

                "Raw Response":
                    "",

                "Error":
                    error_text
            })


            print(
                f"{sheet_name} | "
                f"block {block_num} | "
                f"API ERROR | "
                f"{error_text}"
            )

            continue

        raw_text = (
            response_data[
                "raw_text"
            ]
        )

        parse_error = (
            response_data[
                "parse_error"
            ]
        )

        audit = (
            response_data[
                "parsed"
            ]
        )

        if audit is None:

            parse_failed_blocks += 1


            raw_responses.append({

                "Participant / Sheet":
                    sheet_name,

                "Block":
                    block_num,

                "Background":
                    background,

                "Status":
                    "PARSE ERROR",

                "Raw Response":
                    truncate_excel_text(
                        raw_text
                    ),

                "Error":
                    truncate_excel_text(
                        parse_error
                    )
            })


            print(
                f"{sheet_name} | "
                f"block {block_num} | "
                f"PARSE ERROR"
            )

            continue

        successful_blocks += 1


        raw_responses.append({

            "Participant / Sheet":
                sheet_name,

            "Block":
                block_num,

            "Background":
                background,

            "Status":
                "OK",

            "Raw Response":
                truncate_excel_text(
                    raw_text
                ),

            "Error":
                ""
        })

        row_lookup = {

            int(
                row[
                    "Excel Row"
                ]
            ):
                row

            for _, row
            in block_df.iterrows()
        }


        issues = audit.get(
            "issues",
            []
        )


        if not isinstance(
            issues,
            list
        ):

            print(
                f"{sheet_name} | "
                f"block {block_num} | "
                f"WARNING | "
                f"'issues' is not a list"
            )

            issues = []


        print(
            f"{sheet_name} | "
            f"block {block_num} | "
            f"OK | "
            f"{len(issues)} issues"
        )

        for issue in issues:

            if not isinstance(
                issue,
                dict
            ):

                print(
                    f"{sheet_name} | "
                    f"block {block_num} | "
                    f"Skipping malformed issue"
                )

                continue


            try:

                row_id = int(
                    issue[
                        "row_id"
                    ]
                )

            except Exception:

                print(
                    f"{sheet_name} | "
                    f"block {block_num} | "
                    f"Skipping malformed row_id"
                )

                continue


            if row_id not in row_lookup:

                print(
                    f"{sheet_name} | "
                    f"block {block_num} | "
                    f"Skipping unknown "
                    f"row_id {row_id}"
                )

                continue


            original = (
                row_lookup[
                    row_id
                ]
            )


            action = clean_text(
                original.get(
                    ACTION_COL,
                    ""
                )
            )


            if action == "Prompt":

                text = clean_text(
                    original.get(
                        INPUT_COL,
                        ""
                    )
                )

            else:

                text = clean_text(
                    original.get(
                        OUTPUT_COL,
                        ""
                    )
                )


            current_label = clean_text(
                original.get(
                    OPEN_CODE_COL,
                    ""
                )
            )


            if not current_label:
                current_label = (
                    "NO CODE"
                )


            suggested_label = clean_text(
                issue.get(
                    "suggested_label",
                    ""
                )
            )


            reason = clean_text(
                issue.get(
                    "reason",
                    ""
                )
            )


            results.append({

                "Participant / Sheet":
                    sheet_name,

                "Excel Row":
                    row_id,

                "Action":
                    action,

                "Text":
                    truncate_excel_text(
                        text
                    ),

                "Current Label":
                    current_label,

                "Suggested Label":
                    suggested_label,

                "Reason":
                    truncate_excel_text(
                        reason
                    )
            })

result_df = pd.DataFrame(
    results,
    columns=[
        "Participant / Sheet",
        "Excel Row",
        "Action",
        "Text",
        "Current Label",
        "Suggested Label",
        "Reason"
    ]
)


raw_df = pd.DataFrame(
    raw_responses,
    columns=[
        "Participant / Sheet",
        "Block",
        "Background",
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
            sheet_name="Label Check",
            index=False
        )


        output_ws = (
            writer.book[
                "Label Check"
            ]
        )


        label_widths = {
            "A": 20,
            "B": 12,
            "C": 12,
            "D": 80,
            "E": 35,
            "F": 35,
            "G": 80
        }


        for (
            col,
            width
        ) in label_widths.items():

            output_ws.column_dimensions[
                col
            ].width = width


        for row in (
            output_ws.iter_rows()
        ):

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


        raw_ws = (
            writer.book[
                "Raw Responses"
            ]
        )


        raw_widths = {
            "A": 20,
            "B": 10,
            "C": 22,
            "D": 15,
            "E": 100,
            "F": 80
        }


        for (
            col,
            width
        ) in raw_widths.items():

            raw_ws.column_dimensions[
                col
            ].width = width


        for row in (
            raw_ws.iter_rows()
        ):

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
        "Close label_check.xlsx "
        "in Excel and run the "
        "script again."
    )

    raise

print(
    f"\nSaved to: "
    f"{OUTPUT_PATH}"
)

print(
    f"Successfully audited: "
    f"{successful_blocks}"
)

print(
    f"Parse failures: "
    f"{parse_failed_blocks}"
)

print(
    f"Total flagged labels: "
    f"{len(result_df)}"
)
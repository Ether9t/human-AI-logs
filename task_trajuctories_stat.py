from openpyxl import load_workbook
from collections import defaultdict

INPUT_FILE = "label/trajectory_condition_analysis.xlsx"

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

    if not text:
        return None

    if text.lower() in {
        "n/a",
        "na",
        "nan",
        "none",
        "missing",
        "-"
    }:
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

    return (
        sum((x - m) ** 2 for x in values)
        / (len(values) - 1)
    ) ** 0.5


def calculate_flawed_statistics(
    filename,
    sheet_name="Flawed Manual Coding"
):
    wb = load_workbook(filename, data_only=True)
    ws = wb[sheet_name]

    headers = {
        str(cell.value).strip(): cell.column
        for cell in ws[1]
        if cell.value is not None
    }

    required = [
        "Participant",
        "Position",
        "Trajectory",
        "Detection",
        "Accuracy",
        "Confidence",
    ]

    for name in required:
        if name not in headers:
            raise ValueError(
                f"Cannot find column: {name}"
            )

    trajectory_order = [
        "Focused Engagement",
        "Mode Shifting",
        "Escalating Scrutiny",
        "Reorienting Inquiry",
        "Iterative Scrutiny",
        "No AI Interaction",
    ]

    stats = defaultdict(
        lambda: {
            "N": 0,
            "detection": [],
            "accuracy": [],
            "confidence": [],
        }
    )

    overall = {
        "N": 0,
        "detection": [],
        "accuracy": [],
        "confidence": [],
    }

    missing = []

    for row in range(2, ws.max_row + 1):
        participant = ws.cell(
            row,
            headers["Participant"]
        ).value

        if participant is None:
            continue

        position = ws.cell(
            row,
            headers["Position"]
        ).value

        trajectory = ws.cell(
            row,
            headers["Trajectory"]
        ).value

        detection_raw = ws.cell(
            row,
            headers["Detection"]
        ).value

        accuracy_raw = ws.cell(
            row,
            headers["Accuracy"]
        ).value

        confidence_raw = ws.cell(
            row,
            headers["Confidence"]
        ).value

        detection = parse_binary(detection_raw)
        accuracy = parse_binary(accuracy_raw)
        confidence = parse_confidence(confidence_raw)

        stats[trajectory]["N"] += 1
        overall["N"] += 1

        if detection is not None:
            stats[trajectory]["detection"].append(
                detection
            )
            overall["detection"].append(
                detection
            )
        else:
            missing.append(
                (
                    participant,
                    position,
                    "Detection",
                    detection_raw,
                )
            )

        if accuracy is not None:
            stats[trajectory]["accuracy"].append(
                accuracy
            )
            overall["accuracy"].append(
                accuracy
            )
        else:
            missing.append(
                (
                    participant,
                    position,
                    "Accuracy",
                    accuracy_raw,
                )
            )

        if confidence is not None:
            stats[trajectory]["confidence"].append(
                confidence
            )
            overall["confidence"].append(
                confidence
            )
        else:
            missing.append(
                (
                    participant,
                    position,
                    "Confidence",
                    confidence_raw,
                )
            )

    print()
    print("=" * 100)
    print("FLAWED TASK OUTCOME STATISTICS")
    print("=" * 100)
    print()

    print(f"Total flawed tasks: {overall['N']}")
    print()

    det_n = len(overall["detection"])
    det_yes = sum(overall["detection"])

    acc_n = len(overall["accuracy"])
    acc_yes = sum(overall["accuracy"])

    conf_n = len(overall["confidence"])
    conf_mean = mean(overall["confidence"])
    conf_sd = sample_sd(overall["confidence"])

    print(
        f"Overall Detection: "
        f"{det_yes}/{det_n} "
        f"({det_yes / det_n * 100:.1f}%)"
        if det_n else
        "Overall Detection: N/A"
    )

    print(
        f"Overall Accuracy: "
        f"{acc_yes}/{acc_n} "
        f"({acc_yes / acc_n * 100:.1f}%)"
        if acc_n else
        "Overall Accuracy: N/A"
    )

    if conf_n:
        print(
            f"Overall Confidence: "
            f"N={conf_n}, "
            f"M={conf_mean:.2f}, "
            f"SD={conf_sd:.2f}"
            if conf_sd is not None
            else
            f"Overall Confidence: "
            f"N={conf_n}, "
            f"M={conf_mean:.2f}"
        )

    print()
    print("-" * 100)
    print("BY TRAJECTORY")
    print("-" * 100)

    for trajectory in trajectory_order:
        s = stats[trajectory]

        if s["N"] == 0:
            continue

        d = s["detection"]
        a = s["accuracy"]
        c = s["confidence"]

        print()
        print(
            f"{trajectory} "
            f"(Flawed N={s['N']})"
        )

        if d:
            print(
                f"  Detection: "
                f"{sum(d)}/{len(d)} "
                f"({sum(d) / len(d) * 100:.1f}%)"
            )
        else:
            print("  Detection: N/A")

        if a:
            print(
                f"  Accuracy:  "
                f"{sum(a)}/{len(a)} "
                f"({sum(a) / len(a) * 100:.1f}%)"
            )
        else:
            print("  Accuracy: N/A")

        if c:
            c_mean = mean(c)
            c_sd = sample_sd(c)

            if c_sd is not None:
                print(
                    f"  Confidence: "
                    f"N={len(c)}, "
                    f"M={c_mean:.2f}, "
                    f"SD={c_sd:.2f}"
                )
            else:
                print(
                    f"  Confidence: "
                    f"N={len(c)}, "
                    f"M={c_mean:.2f}"
                )
        else:
            print("  Confidence: N/A")

    print()
    print("-" * 100)
    print("MISSING / N/A VALUES")
    print("-" * 100)

    for participant, position, variable, value in missing:
        print(
            f"{participant}, "
            f"Position {position}: "
            f"{variable} = {value}"
        )

    return stats, overall

def calculate_focused_engagement_subtypes(
    filename,
    sheet_name="Flawed Manual Coding",
    sequence_column=None,
):
    """
    Analyze subtypes within Focused Engagement.

    Reports:
    - subtype frequency
    - Detection
    - Accuracy
    - Confidence

    Focused Engagement subtypes:
        I = Information Seeking
        U = Understanding
        V = Verification
        C = Challenge
    """

    wb = load_workbook(filename, data_only=True)
    ws = wb[sheet_name]

    headers = {
        str(cell.value).strip(): cell.column
        for cell in ws[1]
        if cell.value is not None
    }

    # ------------------------------------------------------------
    # Find sequence / behavior-mode column
    # ------------------------------------------------------------
    if sequence_column is None:
        candidate_columns = [
            "Collapsed Sequence",
            "Sequence",
            "Behavior Sequence",
            "Behavioral Sequence",
            "Human Sequence",
            "Interaction Sequence",
        ]

        for candidate in candidate_columns:
            if candidate in headers:
                sequence_column = candidate
                break

    if sequence_column is None or sequence_column not in headers:
        raise ValueError(
            "Cannot find the sequence column. "
            "Please specify it manually, e.g. "
            "sequence_column='Collapsed Sequence'."
        )

    required = [
        "Participant",
        "Trajectory",
        "Detection",
        "Accuracy",
        "Confidence",
    ]

    for name in required:
        if name not in headers:
            raise ValueError(
                f"Cannot find column: {name}"
            )

    # ------------------------------------------------------------
    # Normalize subtype
    # ------------------------------------------------------------
    subtype_map = {
        "i": "Information Seeking",
        "information seeking": "Information Seeking",

        "u": "Understanding",
        "understanding": "Understanding",

        "v": "Verification",
        "verification": "Verification",

        "c": "Challenge",
        "challenge": "Challenge",
    }

    subtype_order = [
        "Information Seeking",
        "Understanding",
        "Verification",
        "Challenge",
    ]

    def parse_focused_subtype(value):
        if value is None:
            return None

        text = str(value).strip()

        if not text:
            return None

        # Normalize arrows / whitespace
        normalized = (
            text.lower()
            .replace("→", "->")
            .replace("—>", "->")
            .strip()
        )

        # Focused Engagement may contain repeated same modes,
        # e.g. V -> V -> V.
        parts = [
            part.strip()
            for part in normalized.split("->")
            if part.strip()
        ]

        # If sequence is represented by only one label
        if len(parts) == 1:
            return subtype_map.get(parts[0])

        # If raw sequence contains repeated same mode,
        # e.g. V -> V -> V, still classify as Verification.
        mapped_parts = [
            subtype_map.get(part)
            for part in parts
        ]

        if (
            mapped_parts
            and all(x is not None for x in mapped_parts)
            and len(set(mapped_parts)) == 1
        ):
            return mapped_parts[0]

        return None

    # ------------------------------------------------------------
    # Collect statistics
    # ------------------------------------------------------------
    stats = defaultdict(
        lambda: {
            "N": 0,
            "detection": [],
            "accuracy": [],
            "confidence": [],
            "participants": [],
        }
    )

    total_focused = 0
    unclassified = []

    for row in range(2, ws.max_row + 1):

        participant = ws.cell(
            row,
            headers["Participant"]
        ).value

        if participant is None:
            continue

        trajectory = ws.cell(
            row,
            headers["Trajectory"]
        ).value

        if (
            trajectory is None
            or str(trajectory).strip() != "Focused Engagement"
        ):
            continue

        total_focused += 1

        sequence_raw = ws.cell(
            row,
            headers[sequence_column]
        ).value

        subtype = parse_focused_subtype(sequence_raw)

        if subtype is None:
            unclassified.append(
                (
                    participant,
                    sequence_raw,
                )
            )
            continue

        detection_raw = ws.cell(
            row,
            headers["Detection"]
        ).value

        accuracy_raw = ws.cell(
            row,
            headers["Accuracy"]
        ).value

        confidence_raw = ws.cell(
            row,
            headers["Confidence"]
        ).value

        detection = parse_binary(detection_raw)
        accuracy = parse_binary(accuracy_raw)
        confidence = parse_confidence(confidence_raw)

        stats[subtype]["N"] += 1
        stats[subtype]["participants"].append(
            participant
        )

        if detection is not None:
            stats[subtype]["detection"].append(
                detection
            )

        if accuracy is not None:
            stats[subtype]["accuracy"].append(
                accuracy
            )

        if confidence is not None:
            stats[subtype]["confidence"].append(
                confidence
            )

    # ------------------------------------------------------------
    # Print results
    # ------------------------------------------------------------
    print()
    print("=" * 100)
    print(
        f"FOCUSED ENGAGEMENT SUBTYPE ANALYSIS "
        f"({sheet_name})"
    )
    print("=" * 100)

    print()
    print(
        f"Total Focused Engagement episodes: "
        f"{total_focused}"
    )

    print()
    print("-" * 100)
    print("SUBTYPE FREQUENCY")
    print("-" * 100)

    for subtype in subtype_order:
        s = stats[subtype]
        n = s["N"]

        if total_focused:
            pct = n / total_focused * 100
        else:
            pct = 0

        print(
            f"{subtype}: "
            f"{n}/{total_focused} "
            f"({pct:.1f}%)"
        )

    print()
    print("-" * 100)
    print("OUTCOMES BY FOCUSED ENGAGEMENT SUBTYPE")
    print("-" * 100)

    for subtype in subtype_order:
        s = stats[subtype]

        if s["N"] == 0:
            continue

        print()
        print(
            f"{subtype} "
            f"(N={s['N']})"
        )

        d = s["detection"]

        if d:
            print(
                f"  Detection: "
                f"{sum(d)}/{len(d)} "
                f"({sum(d) / len(d) * 100:.1f}%)"
            )
        else:
            print("  Detection: N/A")

        a = s["accuracy"]

        if a:
            print(
                f"  Accuracy:  "
                f"{sum(a)}/{len(a)} "
                f"({sum(a) / len(a) * 100:.1f}%)"
            )
        else:
            print("  Accuracy: N/A")

        c = s["confidence"]

        if c:
            c_mean = mean(c)
            c_sd = sample_sd(c)

            if c_sd is not None:
                print(
                    f"  Confidence: "
                    f"N={len(c)}, "
                    f"M={c_mean:.2f}, "
                    f"SD={c_sd:.2f}"
                )
            else:
                print(
                    f"  Confidence: "
                    f"N={len(c)}, "
                    f"M={c_mean:.2f}"
                )
        else:
            print("  Confidence: N/A")

        print(
            "  Participants: "
            + ", ".join(
                str(p)
                for p in s["participants"]
            )
        )

    if unclassified:
        print()
        print("-" * 100)
        print("UNCLASSIFIED FOCUSED ENGAGEMENT CASES")
        print("-" * 100)

        for participant, sequence in unclassified:
            print(
                f"{participant}: "
                f"Sequence = {sequence}"
            )

    return stats

stats, overall = calculate_flawed_statistics(
    INPUT_FILE
)

focused_stats = calculate_focused_engagement_subtypes(
    INPUT_FILE,
    sheet_name="Flawed Manual Coding",
)
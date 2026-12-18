## User Data
Raw data from participants.

## Output
Extracted excel files from raw data.

## Label

1. `participants/participant_chat.xlsx`: Chat logs of all 24 participants with open codes. Cell colour marks task position (1 yellow, 2 green, 3 blue, 4 orange).

2. `participants/participant_results.xlsx`: Full tab = 96 task rows with per-task form answers; Flaw tab = the 48 Flawed episodes.

3. `participants/participant_statistic.xlsx`: Pre-task and post-task answers per participant.

4. `open_code_statistics.xlsx`: Open-code counts (All / User / AI, then Reference and Flawed). User blocks show main labels (256 prompts) and all labels (316).

5. `trajectory_statistics.xlsx`: Trajectory counts, per-episode trajectories, Flawed and Reference statistics, sequence classes and colour sequences.

## Python Scripts
Regular Analysis:

1. `excel_generate.py`: Convert participant logs in `user_data/` into structured Excel files, results in `output/`.

2. `open_code_statistic.py`: Compute statistics for open codes, results will be in `label/open_code_statistics.xlsx`.

3. `trajectory_statistics.py`: Classify trajectories based on the open-coded behavioral sequences (main label only) and compute statistics with `label/participants/participant_results.xlsx`, results will be in `label/trajectory_statistics.xlsx`.

Others:

1. `check_backup/check_trajectories.py`: Use Claude to check the trajectories(old).

2. `check_backup/check_label.py`: Use Claude to review and validate open-code labels(old).
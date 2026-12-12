## User Data
Raw data from participants.

## Output
Extracted excel files from raw data.

## Label

1. `participants/participant_chat.xlsx`: Chat logs of all 24 participants with the open codes. Cell background colour marks the task position(task1: yellow, task2: green, task3: blue, task4: orange).

2. `participants/participant_results.xlsx`: The Full tab has 96 task rows with each participant's per-task form answers. The Flaw tab has information for the 48 Flawed episodes

3. `participants/participant_statistic.xlsx`: It has the infomation for participants.

4. `open_code_statistics.xlsx`: One sheet with all open-code counts. Blocks are All / User / AI, then the same for Reference and Flawed (light background colors mark user, AI, reference and flawed). User blocks show both the main label (256 coded prompts) and all labels (316).

5. `trajectory_statistics.xlsx`: Everything about behavioral trajectories in one workbook. Trajectory Counts; Episodes (trajectory of each episode with a Condition column, main label only); Flawed Statistics and Reference Statistics (detection, accuracy and ratings by trajectory); Sequence Classes (each distinct sequence and its trajectory class); Color Sequences (the color-coded sequence of every episode).

## Python Scripts
Regular Analysis:

1. `excel_generate.py`: Convert participant logs in `user_data/` into structured Excel files, results in `output/`.

2. `open_code_statistic.py`: Compute statistics for open codes, results will be in `label/open_code_statistics.xlsx`.

3. `trajectory_statistics.py`: Classify trajectories based on the open-coded behavioral sequences (main label only) and compute statistics with `label/participants/participant_results.xlsx`, results will be in `label/trajectory_statistics.xlsx`.

Others:

1. `check_backup/check_trajectories.py`: Use Claude to check the trajectories(old).

2. `check_backup/check_label.py`: Use Claude to review and validate open-code labels(old).
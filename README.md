## User Data
Raw data from participants.

## Output
Extracted excel files from raw data.

## Label

1. `participants/participant_chat.xlsx`: Chat logs of all 24 participants with the open codes. Cell background colour marks the task position(task1: yellow, task2: green, task3: blue, task4: orange).

2. `participants/participant_results.xlsx`: The Full tab has 96 task rows with each participant's per-task form answers. The Flaw tab has information for the 48 Flawed episodes

3. `participants/participant_statistic.xlsx`: It has the infomation for participants.

4. `results.xlsx`: Summary uses the main label only (256 coded prompts); Complete counts all 316 coded prompt.

5. `color_classification.xlsx`: Sequences classified by the color-coded behavioral modes.

6. `trajectory_analysis.xlsx`: Flawed Trajectories, Reference Trajectories and Trajectory Counts for the five trajectory patterns (main label only).

7. `statistics.xlsx`: Statistics for all episodes: by trajectory.

## Python Scripts
Regular Analysis:

1. `excel_generate.py`: Convert participant logs in `user_data/` into structured Excel files, results in `output/`.

2. `open_code_statistic.py`: Compute statistics for open codes, results will be in `label/results.xlsx`.

3. `calculate_color.py`: Classify sequences based on the color-coded categories, results will be in `label/color_classification.xlsx`.

4. `task_trajectories.py`: Classify trajectories based on open-coded behavioral sequences (main label only), results will be in `label/trajectory_analysis.xlsx`.

5. `task_trajectories_stat.py`: Computes statistics for `label/participants/participant_results.xlsx`, results will be in `label/statistics.xlsx`.

Others:

1. `check_backup/check_trajectories.py`: Use Claude to check the trajectories(old).

2. `check_backup/check_label.py`: Use Claude to review and validate open-code labels(old).
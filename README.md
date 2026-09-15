## User Data
Raw data from participants.

## Output
Extracted excel files from raw data.

# Label
Generated excel files from python code.

## Python Scripts
Regular Analysis:

1. `excel_generate.py`: Convert participant logs in `user_data/` into structured Excel files, results in `output/`.
2. `open_code_statistic.py`: Compute statistics for open codes, results will be in `label/Results.xlsx`.
3. `calculate_color.py`: Classify sequences based on the color-coded categories, results will be in `label/Color_Classification.xlsx`.
4. `task_trajectories.py`: Classify trajectories based on open-coded behavioral sequences, results will be in `label/Trajectory_Analysis.xlsx`, contains a manual coding sheet for all flawed tasks.
5. `task_trajectories_stat.py`: Computes detection rate, accuracy rate, and confidence statistics based on the manual coding sheet, results will be in `label/Trajectory_Analysis.xlsx`.

Others:

1. `check_backup/check_trajectories.py`: Use Claude to check the trajectories(old).
2. `check_backup/check_label.py`: Use Claude to review and validate open-code labels(old).
#!/bin/bash

# Directory where the files are located
DIR="/Users/akezh/Desktop/imc-prosperity/imc-prosperity-3-backtester/prosperity3bt/resources/round3"

# Find all files matching the pattern
for file in "$DIR"/prices_round_2_day_*.csv; do
    if [ -f "$file" ]; then
        # Create new filename by replacing round_2 with round_3
        new_file="${file/prices_round_2_day_/prices_round_3_day_}"
        
        # Perform the rename
        echo "Renaming: $file to $new_file"
        mv "$file" "$new_file"
    fi
done

echo "Renaming complete!"

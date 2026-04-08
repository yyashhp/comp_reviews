#!/bin/bash

# Script to rename price files
# Original files -> _V suffix
# _F suffix files -> Original files

BASE_DIR="/Users/akezh/Desktop/imc-prosperity/imc-prosperity-3-backtester/prosperity3bt/resources/round5"

# Check if the directory exists
if [ ! -d "$BASE_DIR" ]; then
    echo "Error: Directory $BASE_DIR does not exist"
    exit 1
fi

# Move to the directory
cd "$BASE_DIR"

# Rename original files to _V suffix
for day in 2 3 4; do
    ORIG_FILE="prices_round_5_day_${day}.csv"
    NEW_FILE="prices_round_5_day_${day}_F.csv"
    
    if [ -f "$ORIG_FILE" ]; then
        echo "Renaming $ORIG_FILE to $NEW_FILE"
        mv "$ORIG_FILE" "$NEW_FILE"
    else
        echo "Warning: $ORIG_FILE not found"
    fi
done

# Rename _F files to original names
for day in 2 3 4; do
    F_FILE="prices_round_5_day_${day}_V.csv"
    ORIG_FILE="prices_round_5_day_${day}.csv"
    
    if [ -f "$F_FILE" ]; then
        echo "Renaming $F_FILE to $ORIG_FILE"
        mv "$F_FILE" "$ORIG_FILE"
    else
        echo "Warning: $F_FILE not found"
    fi
done

echo "Renaming complete!"

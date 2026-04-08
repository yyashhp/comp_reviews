#!/bin/bash
export PYTHONPATH=$PYTHONPATH:/Users/akezh/Desktop/imc-prosperity/imc-prosperity-3-backtester
python -m prosperity3bt "$@"


# ./run_backtester.sh round1/round1-v3.py 2 --match-trades all
# ./run_backtester.sh round2/round2-v1.py 2 --match-trades all
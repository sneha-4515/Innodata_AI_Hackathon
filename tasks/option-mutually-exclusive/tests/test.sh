#!/bin/bash
set -uo pipefail

mkdir -p /logs/verifier
cp /tests/test_feature_option_mutually_exclusive.py /app/tests/test_feature_option_mutually_exclusive.py
cd /app
python /tests/verify_reward.py

#!/bin/bash
set -uo pipefail

mkdir -p /logs/verifier
cp /tests/test_feature_help_option_grouping.py /app/tests/test_feature_help_option_grouping.py
cd /app
python /tests/verify_reward.py

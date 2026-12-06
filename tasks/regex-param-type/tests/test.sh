#!/bin/bash
set -uo pipefail

mkdir -p /logs/verifier
cp /tests/test_feature_regex_param_type.py /app/tests/test_feature_regex_param_type.py
cd /app
python /tests/verify_reward.py

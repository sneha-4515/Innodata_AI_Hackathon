#!/bin/bash
set -uo pipefail

mkdir -p /logs/verifier
cp /tests/test_feature_context_scoped_defaults.py /app/tests/test_feature_context_scoped_defaults.py
cd /app
python /tests/verify_reward.py

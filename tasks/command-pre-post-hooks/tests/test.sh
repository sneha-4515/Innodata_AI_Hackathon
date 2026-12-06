#!/bin/bash
set -uo pipefail

mkdir -p /logs/verifier
cp /tests/test_feature_command_pre_post_hooks.py /app/tests/test_feature_command_pre_post_hooks.py
cd /app
python /tests/verify_reward.py

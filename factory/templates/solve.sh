#!/bin/bash
cd /app && git apply "$(dirname "$0")/feature.patch"

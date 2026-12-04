#!/bin/bash
# Remove only what the factory made: anything labelled task-factory=1, plus the images
# Harbor's Compose builds for our trials (task_NN__<id>__env-main). Nothing else on
# the machine is touched.
set -uo pipefail
ids="$(docker ps -aq --filter label=task-factory=1)"
[ -n "$ids" ] && docker rm -f $ids >/dev/null && echo "removed $(echo "$ids" | wc -w) container(s)"
images="$( (docker images -q --filter label=task-factory=1
            docker images -q --filter 'reference=task_*__env-main') | sort -u)"
[ -n "$images" ] && docker rmi -f $images >/dev/null && echo "removed $(echo "$images" | wc -w) image(s)"
echo "docker clean done"

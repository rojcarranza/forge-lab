#!/bin/sh
# Replays the orders of proofs/tla/ClusterInfo.tla that could break R5 on the shipped scripts.
# Exits 0 only when none of them leaves an info file it should not.
exec python3 "$(dirname "$0")/R5.py"

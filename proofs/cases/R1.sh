#!/bin/sh
# Runs the shipped provision.py and deprovision.py on each case, against a stand-in host.
exec python3 "$(dirname "$0")/R1.py"

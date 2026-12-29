#!/bin/sh
# Runs provision.py on the cases of R2.txt: one run a line in, one answer a line out.
# R2.txt holds every listing against each config, then each missing program, then other cluster names.
exec python3 proofs/cases/R2.py

#!/bin/sh
# Runs provision.py, then install.py, on the clusters of R8.txt: one cluster a line in, one answer a line out.
# R8.txt holds every cluster of up to three nodes over six address lists, then larger ones.
PYTHONDONTWRITEBYTECODE=1 exec python3 proofs/cases/R8.py

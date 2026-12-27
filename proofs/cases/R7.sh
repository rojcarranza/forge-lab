#!/bin/sh
# Runs install.py on the cases of R7.txt: one case a line in, one answer a line out.
# R7.txt holds one install for every set of stored passwords, one of them of a technology that is
# gone, then every two installs in a row on a cluster that has none, then for every set of stored
# passwords an install that cannot save followed by the same one with room again.
PYTHONDONTWRITEBYTECODE=1 exec python3 proofs/cases/R7.py

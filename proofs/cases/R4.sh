#!/bin/sh
# Runs provision.py on the clusters of R4.txt: one cluster a line in, one answer a line out.
# R4.txt holds every mix of three technologies, each absent, on or off, on two sets of cluster nodes,
# then clusters with keycloak, the lab1 and reference sizing, and a two-digit node count. Each comes
# with VMs left out in turn: none, the first, the last, all but the first, all.
PYTHONDONTWRITEBYTECODE=1 exec python3 proofs/cases/R4.py

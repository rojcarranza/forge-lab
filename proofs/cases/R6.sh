#!/bin/sh
# Runs provision.py and Ansible on the clusters of R6.txt: one cluster a line in, one answer a line out.
# R6.txt holds every mix of technologies each cluster type allows, with a password saved for every key,
# then clusters with none saved and one with some.
command -v ansible-playbook >/dev/null || { echo "ansible-playbook is missing; install Ansible" >&2; exit 1; }
PYTHONDONTWRITEBYTECODE=1 exec python3 proofs/cases/R6.py

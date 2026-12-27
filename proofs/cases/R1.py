"""Plays each case on the shipped scripts and prints the VMs left on the host.

A case is a history of events, split by spaces:
  up:<checkout>:<cluster>:<role>,<role>[:<made>]   provision; the apply dies after <made> VMs
  down:<checkout>:<cluster>                        deprovision
  launch:<vm>  erase:<vm>                          a VM made, or deleted for good, by hand
  trash:<vm>                                       a VM deleted by hand, still recoverable
"""

import sys

from host import fresh_host


def play(host, event):
    kind, *rest = event.split(":")
    if kind == "up":
        made = int(rest[3]) if len(rest) > 3 else 99
        host.provision(rest[0], rest[1], rest[2].split(","), made)
    elif kind == "down":
        host.deprovision(rest[0], rest[1])
    elif kind == "launch":
        host.vms[rest[0]] = True
    elif kind == "erase":
        del host.vms[rest[0]]
    elif kind == "trash":
        host.vms[rest[0]] = False
    else:
        raise ValueError(f"unreadable event {event}")


for case in sys.stdin:
    with fresh_host() as host:
        for event in case.split():
            play(host, event)
        print(" ".join(sorted(host.vms)) or "none")

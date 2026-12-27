---------------------------- MODULE ClusterInfo ----------------------------
\* One cluster's info file, over any number of provisions and teardowns.
\* Bamboo runs provision and deprovision from separate checkouts, and either run can die between
\* two steps. The host agent runs one job at a time, so two runs on one cluster never overlap.
EXTENDS Naturals

CONSTANTS
  Checkouts,      \* where a run can start from
  VerifyFirst,    \* TRUE is the design; FALSE registers the cluster without waiting for verify
  SharedRegistry  \* TRUE is the design: every checkout finds the registry through the host's pointer

VARIABLES
  run,     \* the step the current run is at; "idle" when none runs
  from,    \* the checkout the current run started from
  vms,     \* whether the cluster has VMs
  passed,  \* whether the VMs that stand now passed verification
  info     \* the registries that hold an info file for the cluster
vars == <<run, from, vms, passed, info>>

Host == "host"
Registry(checkout) == IF SharedRegistry THEN Host ELSE checkout

Init == run = "idle" /\ from \in Checkouts /\ vms = FALSE /\ passed = FALSE /\ info = {}

Provision == run = "idle" /\ ~vms /\ run' = "building" /\ from' \in Checkouts
             /\ vms' = TRUE /\ passed' = FALSE /\ UNCHANGED info
Install == run = "building" /\ run' = "installed" /\ UNCHANGED <<from, vms, passed, info>>
Verify == run = "installed" /\ run' = "verified" /\ passed' = TRUE /\ UNCHANGED <<from, vms, info>>
Register == run = (IF VerifyFirst THEN "verified" ELSE "installed") /\ run' = "idle"
            /\ info' = info \union {Registry(from)} /\ UNCHANGED <<from, vms, passed>>

\* A teardown is allowed on any cluster, half built or already gone.
Deprovision == run = "idle" /\ run' = "removing" /\ from' \in Checkouts
               /\ vms' = FALSE /\ passed' = FALSE /\ UNCHANGED info
Unregister == run = "removing" /\ run' = "removed" /\ info' = info \ {Registry(from)}
              /\ UNCHANGED <<from, vms, passed>>
Finish == run = "removed" /\ run' = "idle" /\ UNCHANGED <<from, vms, passed, info>>

\* Any step can fail, a failed verification included, and ends its run there.
Die == run # "idle" /\ run' = "idle" /\ UNCHANGED <<from, vms, passed, info>>

\* Somebody deletes the VMs by hand, which leaves the info file.
Erase == run = "idle" /\ vms /\ vms' = FALSE /\ passed' = FALSE /\ UNCHANGED <<run, from, info>>

Next == Provision \/ Install \/ Verify \/ Register \/ Deprovision \/ Unregister \/ Finish
        \/ Die \/ Erase

Spec == Init /\ [][Next]_vars

\* R5: A cluster's info file is written only after the cluster passes verification, and
\* deprovisioning removes it.
R5 == [][/\ (Register => passed)
         /\ (Finish => info = {})]_vars

=============================================================================

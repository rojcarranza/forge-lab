/-!
R2: Provisioning stops before it changes anything when the cluster name already has VMs.

The words come from README.md, "Provisioning a cluster", and docs/provision-usage.md: a name has VMs
when multipass lists one under the `<cluster>-` prefix. The code this describes is the order of steps
in `provision.py`, `multipass.list_vms`, and how `proc.py` ends a run that cannot go on.
proofs/cases/R2.sh runs that code on the cases in R2.txt.

Left out: a VM somebody else launches after the check has read the list.
-/

abbrev Name := List Char

/-- What a run finds on the machine. -/
structure Host where
  /-- The config the run asks for is there and sound. -/
  config : Bool
  /-- Every program provisioning needs is installed. -/
  tools : Bool
  /-- `multipass list` works, and what it prints can be read. -/
  answers : Bool
  /-- The names of all VMs, deleted ones that can still be recovered included. -/
  vms : List Name

inductive Stop where
  | badName
  | noConfig
  | missingTool
  | noAnswer
  | nameTaken

inductive Change where
  /-- The generated variables file is written. -/
  | varFile
  /-- Terraform starts. It builds the VMs, and every later stage comes after it. -/
  | terraform
deriving DecidableEq

inductive Step where
  | checkName
  | readConfig
  | findTools
  | checkVMs
  | change (c : Change)

/-- What `provision.py` does, in its order. -/
def script : List Step :=
  [.checkName, .readConfig, .findTools, .checkVMs, .change .varFile, .change .terraform]

def validName (cluster : Name) : Bool :=
  !cluster.isEmpty && cluster.all fun c =>
    ('a' ≤ c && c ≤ 'z') || ('0' ≤ c && c ≤ '9') || c == '-'

/-- Why a step ends the run, if it does. -/
def Step.stops (host : Host) (cluster : Name) : Step → Option Stop
  | .checkName => if validName cluster then none else some .badName
  | .readConfig => if host.config then none else some .noConfig
  | .findTools => if host.tools then none else some .missingTool
  | .checkVMs =>
    if !host.answers then some .noAnswer
    else if host.vms.any (cluster ++ ['-']).isPrefixOf then some .nameTaken
    else none
  | .change _ => none

structure Result where
  changes : List Change
  stopped : Option Stop

def run (host : Host) (cluster : Name) : List Step → Result
  | [] => ⟨[], none⟩
  | step :: rest =>
    match step.stops host cluster with
    | some why => ⟨[], some why⟩
    | none =>
      let after := run host cluster rest
      match step with
      | .change c => { after with changes := c :: after.changes }
      | _ => after

def provision (host : Host) (cluster : Name) : Result := run host cluster script

/-- Some VM is called `<cluster>-<anything>`. -/
def Host.hasVMs (host : Host) (cluster : Name) : Prop :=
  ∃ rest : Name, cluster ++ '-' :: rest ∈ host.vms

theorem prefix_iff (host : Host) (cluster : Name) :
    host.vms.any (cluster ++ ['-']).isPrefixOf = true ↔ host.hasVMs cluster := by
  simp only [List.any_eq_true, List.isPrefixOf_iff_prefix, Host.hasVMs]
  constructor
  · rintro ⟨vm, mem, rest, rfl⟩
    exact ⟨rest, by simpa using mem⟩
  · rintro ⟨rest, mem⟩
    exact ⟨_, mem, rest, by simp⟩

/-- Whatever else is true of the machine, and also when multipass cannot say which VMs there are. -/
theorem R2 (host : Host) (cluster : Name) (taken : host.hasVMs cluster) :
    (provision host cluster).changes = [] ∧ (provision host cluster).stopped ≠ none := by
  have found := (prefix_iff host cluster).2 taken
  cases name : validName cluster <;> cases config : host.config <;> cases tools : host.tools <;>
    cases answers : host.answers <;>
    simp [provision, script, run, Step.stops, name, config, tools, answers, found]

/-- The rule is not kept by refusing everything: a free name is built. -/
theorem free_name_builds (host : Host) (cluster : Name) (name : validName cluster = true)
    (config : host.config = true) (tools : host.tools = true) (answers : host.answers = true)
    (free : ¬ host.hasVMs cluster) :
    provision host cluster = ⟨[.varFile, .terraform], none⟩ := by
  have found : host.vms.any (cluster ++ ['-']).isPrefixOf = false := by
    simpa using mt (prefix_iff host cluster).1 free
  simp [provision, script, run, Step.stops, name, config, tools, answers, found]

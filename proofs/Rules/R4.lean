/-!
R4: A cluster gets the VMs its config enables and no others, so a disabled technology adds none.

The words come from VISION.md and docs/provision-usage.md, "How many VMs to expect". The code this
describes is `ClusterConfig.roles` and `nodes_map` in `clusterconfig.py`, the var-file `provision.py`
hands Terraform, and the check of the inventory in `inventory.py`; proofs/cases/R4.sh runs that code
on the cases in R4.txt. Terraform is taken to build one VM for each name it is handed, as `for_each`
in the multipass module says.
-/

/-- A kind of node, such as compute, and how many VMs of it the config asks for. -/
structure Role where
  name : String
  count : Nat
deriving Inhabited

structure Technology where
  name : String
  enabled : Bool
  nodes : List Role

structure Config where
  clusterNodes : List Role
  technologies : List Technology

/-- A technology's nodes carry its name, so two technologies can each own a master. -/
def Technology.roles (tech : Technology) : List Role :=
  tech.nodes.map fun node => { node with name := tech.name ++ "-" ++ node.name }

/-- The rule's own words for what a config enables; the code's way to work it out is `rolesOf`. -/
def Enables (config : Config) (role : Role) : Prop :=
  role ∈ config.clusterNodes ∨
    ∃ tech ∈ config.technologies, tech.enabled = true ∧ role ∈ tech.roles

def vmName (cluster : String) (role : Role) (number : Nat) : String :=
  cluster ++ "-" ++ role.name ++ "-" ++ toString number

def rolesOf (config : Config) : List Role :=
  config.clusterNodes ++ (config.technologies.filter (·.enabled)).flatMap Technology.roles

/-- The VMs Terraform is asked to build. -/
def asked (cluster : String) (config : Config) : List String :=
  (rolesOf config).flatMap fun role =>
    (List.range role.count).map fun index => vmName cluster role (index + 1)

/-- The VMs something is installed on, where `listed` says which VMs multipass lists after the
build. The inventory holds only those. -/
def installedOn (cluster : String) (config : Config) (listed : String → Bool) : List String :=
  let inventory := (asked cluster config).filter listed
  if (asked cluster config).all inventory.contains then inventory else []

theorem mem_rolesOf (config : Config) (role : Role) :
    role ∈ rolesOf config ↔ Enables config role := by
  simp only [rolesOf, Enables, List.mem_append, List.mem_flatMap, List.mem_filter, and_assoc]

theorem mem_asked (cluster : String) (config : Config) (vm : String) :
    vm ∈ asked cluster config ↔
      ∃ role, Enables config role ∧
        ∃ number, 1 ≤ number ∧ number ≤ role.count ∧ vm = vmName cluster role number := by
  simp only [asked, List.mem_flatMap, List.mem_map, List.mem_range, mem_rolesOf]
  constructor
  · rintro ⟨role, enabled, index, below, rfl⟩
    exact ⟨role, enabled, index + 1, by omega, by omega, rfl⟩
  · rintro ⟨role, enabled, number, low, high, rfl⟩
    exact ⟨role, enabled, number - 1, by omega, by rw [Nat.sub_add_cancel low]⟩

theorem R4 (cluster : String) (config : Config) (listed : String → Bool) :
    (∀ vm, vm ∈ asked cluster config ↔
      ∃ role, Enables config role ∧
        ∃ number, 1 ≤ number ∧ number ≤ role.count ∧ vm = vmName cluster role number) ∧
    ((∀ vm ∈ asked cluster config, listed vm = true) →
      installedOn cluster config listed = asked cluster config) ∧
    ((∃ vm ∈ asked cluster config, listed vm = false) →
      installedOn cluster config listed = []) := by
  refine ⟨mem_asked cluster config, ?_, ?_⟩
  · intro all
    have whole : (asked cluster config).filter listed = asked cluster config :=
      List.filter_eq_self.mpr all
    simp [installedOn, whole]
  · rintro ⟨vm, mem, absent⟩
    unfold installedOn
    simp only
    split
    · rename_i every
      have here := List.all_eq_true.mp every vm mem
      simp [absent] at here
    · rfl

/-- The rule's last words: a disabled technology changes nothing, whatever sizing it keeps. -/
theorem disabled_adds_none (cluster : String) (nodes : List Role) (before after : List Technology)
    (tech : Technology) (off : tech.enabled = false) :
    asked cluster ⟨nodes, before ++ tech :: after⟩ = asked cluster ⟨nodes, before ++ after⟩ := by
  simp [asked, rolesOf, off]

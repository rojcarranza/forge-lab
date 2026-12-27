/-!
R1: Deprovisioning a cluster deletes that cluster's VMs and no other VM.

It covers the record of each cluster's VMs (`forgelab/ownership.py`), the Terraform state each
checkout keeps (`forgelab/terraform.py`) and the teardown (`deprovision.py`). A VM's owner is a fact
of the world here: the teardown never reads it, since the real program cannot.

Left out: two runs at once, a VM multipass fails to delete, and VMs built before the record existed.
-/

abbrev Name := List Char

structure VM where
  name : Name
  /-- The cluster it was built for, or none for a VM somebody launched by hand. -/
  owner : Option Name
deriving DecidableEq

structure Lab where
  /-- Every VM multipass lists, deleted ones that can still be recovered included. -/
  vms : List VM := []
  /-- (cluster, VM): the names each cluster was built with. -/
  records : List (Name × Name) := []
  /-- (checkout, cluster, VM): what Terraform's state in each checkout lists. -/
  state : List (Nat × Name × Name) := []
  /-- Every name a cluster was ever built with. -/
  built : List Name := []

def vmName (cluster role : Name) : Name := cluster ++ '-' :: role

inductive Event where
  /-- Provision from a checkout. The apply dies after `made` VMs, when that is fewer than all. -/
  | up (checkout : Nat) (cluster : Name) (roles : List Name) (made : Nat)
  /-- Deprovision from a checkout. -/
  | down (checkout : Nat) (cluster : Name)
  /-- Somebody launches a VM by hand, under a name no cluster was built with. -/
  | launch (name : Name)
  /-- Somebody deletes a VM by hand, for good. -/
  | erase (name : Name)

def Lab.recorded (lab : Lab) (cluster name : Name) : Bool :=
  lab.records.any fun r => r.1 = cluster ∧ r.2 = name

def Lab.recordedElsewhere (lab : Lab) (cluster name : Name) : Bool :=
  lab.records.any fun r => r.1 ≠ cluster ∧ r.2 = name

def Lab.inState (lab : Lab) (checkout : Nat) (cluster name : Name) : Bool :=
  lab.state.any fun s => s.1 = checkout ∧ s.2.1 = cluster ∧ s.2.2 = name

/-- What a teardown deletes: the recorded VMs, and those only Terraform's state still lists. -/
def Lab.doomed (lab : Lab) (checkout : Nat) (cluster name : Name) : Bool :=
  lab.recorded cluster name ||
    (lab.inState checkout cluster name && !lab.recordedElsewhere cluster name)

def Lab.up (lab : Lab) (checkout : Nat) (cluster : Name) (roles : List Name) (made : Nat) : Lab :=
  if lab.vms.any fun vm => (cluster ++ ['-']).isPrefixOf vm.name then lab else
  let names := roles.map (vmName cluster)
  { vms := lab.vms ++ (names.take made).map fun n => ⟨n, some cluster⟩
    records := (lab.records.filter fun r => r.1 ≠ cluster ∧ r.2 ∉ names) ++ names.map (cluster, ·)
    state := (lab.state.filter fun s => ¬(s.1 = checkout ∧ s.2.1 = cluster)) ++
      (names.take made).map (checkout, cluster, ·)
    built := lab.built ++ names }

def Lab.down (lab : Lab) (checkout : Nat) (cluster : Name) : Lab :=
  { lab with
    vms := lab.vms.filter fun vm => !lab.doomed checkout cluster vm.name
    records := lab.records.filter fun r => r.1 ≠ cluster
    state := lab.state.filter fun s => ¬(s.1 = checkout ∧ s.2.1 = cluster) }

def Lab.step (lab : Lab) : Event → Lab
  | .up checkout cluster roles made => lab.up checkout cluster roles made
  | .down checkout cluster => lab.down checkout cluster
  | .launch name =>
    if name ∈ lab.built ∨ lab.vms.any (·.name = name) then lab
    else { lab with vms := lab.vms ++ [⟨name, none⟩] }
  | .erase name => { lab with vms := lab.vms.filter (·.name ≠ name) }

def run (events : List Event) : Lab := events.foldl Lab.step {}

/-- What holds after every event, and makes a teardown exact. -/
structure Lab.Sound (lab : Lab) : Prop where
  named : ∀ vm ∈ lab.vms, ∀ c, vm.owner = some c → (c ++ ['-']) <+: vm.name
  recorded : ∀ vm ∈ lab.vms, ∀ c, vm.owner = some c → (c, vm.name) ∈ lab.records
  oneOwner : ∀ a ∈ lab.records, ∀ b ∈ lab.records, a.2 = b.2 → a.1 = b.1
  recordBuilt : ∀ r ∈ lab.records, r.2 ∈ lab.built
  stateBuilt : ∀ s ∈ lab.state, s.2.2 ∈ lab.built
  byHand : ∀ vm ∈ lab.vms, vm.owner = none → vm.name ∉ lab.built

theorem up_sound {lab : Lab} (h : lab.Sound) (co c roles made) : (lab.up co c roles made).Sound := by
  unfold Lab.up
  split
  · exact h
  · next free =>
    -- Refusing while a VM carries the prefix keeps every new name off the VMs that stand.
    have fresh : ∀ vm ∈ lab.vms, vm.name ∉ roles.map (vmName c) := by
      intro vm hv hn
      obtain ⟨role, _, e⟩ := List.mem_map.1 hn
      apply free
      simp only [List.any_eq_true]
      exact ⟨vm, hv, by simp [← e, vmName, List.isPrefixOf_iff_prefix, List.prefix_append_right_inj]⟩
    have prefixed : ∀ n ∈ roles.map (vmName c), (c ++ ['-']) <+: n := by
      intro n hn
      obtain ⟨role, _, e⟩ := List.mem_map.1 hn
      exact ⟨role, by simp [← e, vmName]⟩
    have taken : ∀ n ∈ (roles.map (vmName c)).take made, n ∈ roles.map (vmName c) :=
      fun n hn => List.mem_of_mem_take hn
    have old : ∀ vm ∈ lab.vms, ∀ d, vm.owner = some d → d ≠ c := by
      intro vm hv d hd e
      apply free
      simp only [List.any_eq_true]
      exact ⟨vm, hv, by simpa [List.isPrefixOf_iff_prefix, e] using h.named vm hv d hd⟩
    constructor
    · intro vm hv d hd
      rcases List.mem_append.1 hv with hv | hv
      · exact h.named vm hv d hd
      · obtain ⟨n, hn, rfl⟩ := List.mem_map.1 hv
        cases hd
        exact prefixed n (taken n hn)
    · intro vm hv d hd
      rcases List.mem_append.1 hv with hv | hv
      · refine List.mem_append_left _ (List.mem_filter.2 ⟨h.recorded vm hv d hd, ?_⟩)
        exact decide_eq_true ⟨old vm hv d hd, fresh vm hv⟩
      · obtain ⟨n, hn, rfl⟩ := List.mem_map.1 hv
        cases hd
        exact List.mem_append_right _ (List.mem_map.2 ⟨n, taken n hn, rfl⟩)
    · intro a ha b hb e
      simp only [List.mem_append, List.mem_filter, List.mem_map, decide_eq_true_eq] at ha hb
      rcases ha with ⟨ha, _, ha'⟩ | ⟨n, hn, rfl⟩ <;> rcases hb with ⟨hb, _, hb'⟩ | ⟨m, hm, rfl⟩
      · exact h.oneOwner a ha b hb e
      · exact absurd (e ▸ hm) ha'
      · exact absurd (e ▸ hn) hb'
      · rfl
    · intro r hr
      simp only [List.mem_append, List.mem_filter] at hr
      rcases hr with ⟨hr, _⟩ | hr
      · exact List.mem_append_left _ (h.recordBuilt r hr)
      · obtain ⟨n, hn, rfl⟩ := List.mem_map.1 hr
        exact List.mem_append_right _ hn
    · intro s hs
      simp only [List.mem_append, List.mem_filter] at hs
      rcases hs with ⟨hs, _⟩ | hs
      · exact List.mem_append_left _ (h.stateBuilt s hs)
      · obtain ⟨n, hn, rfl⟩ := List.mem_map.1 hs
        exact List.mem_append_right _ (taken n hn)
    · intro vm hv hd hb
      rcases List.mem_append.1 hv with hv | hv
      · rcases List.mem_append.1 hb with hb | hb
        · exact h.byHand vm hv hd hb
        · exact fresh vm hv hb
      · obtain ⟨n, _, rfl⟩ := List.mem_map.1 hv
        cases hd

theorem doomed_iff {lab : Lab} (h : lab.Sound) (co c) {vm : VM} (hv : vm ∈ lab.vms) :
    lab.doomed co c vm.name = true ↔ vm.owner = some c := by
  simp only [Lab.doomed, Lab.recorded, Lab.inState, Lab.recordedElsewhere, Bool.or_eq_true,
    Bool.and_eq_true, Bool.not_eq_true', List.any_eq_true, List.any_eq_false, decide_eq_true_eq]
  constructor
  · intro gone
    cases ho : vm.owner with
    | none =>
      rcases gone with ⟨r, hr, _, e⟩ | ⟨⟨s, hs, _, _, e⟩, _⟩
      · exact absurd (e ▸ h.recordBuilt r hr) (h.byHand vm hv ho)
      · exact absurd (e ▸ h.stateBuilt s hs) (h.byHand vm hv ho)
    | some d =>
      have mine := h.recorded vm hv d ho
      rcases gone with ⟨r, hr, e, e'⟩ | ⟨_, elsewhere⟩
      · rw [← e, h.oneOwner r hr _ mine e']
      · by_cases e : d = c
        · rw [e]
        · exact absurd ⟨e, rfl⟩ (elsewhere _ mine)
  · intro ho
    exact .inl ⟨_, h.recorded vm hv c ho, rfl, rfl⟩

theorem down_sound {lab : Lab} (h : lab.Sound) (co c) : (lab.down co c).Sound := by
  have keep : ∀ vm ∈ (lab.down co c).vms, vm ∈ lab.vms ∧ vm.owner ≠ some c := by
    intro vm hv
    obtain ⟨hv, k⟩ := List.mem_filter.1 hv
    refine ⟨hv, fun ho => ?_⟩
    simp [(doomed_iff h co c hv).2 ho] at k
  constructor
  · exact fun vm hv => h.named vm (keep vm hv).1
  · intro vm hv d hd
    refine List.mem_filter.2 ⟨h.recorded vm (keep vm hv).1 d hd, decide_eq_true fun e => ?_⟩
    exact (keep vm hv).2 (by rw [hd]; exact congrArg some e)
  · exact fun a ha b hb => h.oneOwner a (List.mem_filter.1 ha).1 b (List.mem_filter.1 hb).1
  · exact fun r hr => h.recordBuilt r (List.mem_filter.1 hr).1
  · exact fun s hs => h.stateBuilt s (List.mem_filter.1 hs).1
  · exact fun vm hv => h.byHand vm (keep vm hv).1

theorem step_sound {lab : Lab} (h : lab.Sound) (event) : (lab.step event).Sound := by
  cases event with
  | up co c roles made => exact up_sound h co c roles made
  | down co c => exact down_sound h co c
  | launch name =>
    simp only [Lab.step]
    split
    · exact h
    · next free =>
      constructor
      · intro vm hv d hd
        rcases List.mem_append.1 hv with hv | hv
        · exact h.named vm hv d hd
        · cases List.mem_singleton.1 hv; cases hd
      · intro vm hv d hd
        rcases List.mem_append.1 hv with hv | hv
        · exact h.recorded vm hv d hd
        · cases List.mem_singleton.1 hv; cases hd
      · exact h.oneOwner
      · exact h.recordBuilt
      · exact h.stateBuilt
      · intro vm hv hd
        rcases List.mem_append.1 hv with hv | hv
        · exact h.byHand vm hv hd
        · cases List.mem_singleton.1 hv
          exact fun hb => free (.inl hb)
  | erase name =>
    have sub : ∀ vm ∈ lab.vms.filter (·.name ≠ name), vm ∈ lab.vms :=
      fun vm hv => (List.mem_filter.1 hv).1
    exact ⟨fun vm hv => h.named vm (sub vm hv), fun vm hv => h.recorded vm (sub vm hv),
      h.oneOwner, h.recordBuilt, h.stateBuilt, fun vm hv => h.byHand vm (sub vm hv)⟩

theorem run_sound (events : List Event) : (run events).Sound := by
  have go : ∀ (events : List Event) (lab : Lab), lab.Sound → (events.foldl Lab.step lab).Sound := by
    intro events
    induction events with
    | nil => exact fun _ h => h
    | cons e es ih => exact fun lab h => ih _ (step_sound h e)
  exact go events {} (by constructor <;> simp)

/-- After any history, deprovisioning leaves exactly the VMs that are not the cluster's. -/
theorem R1 (history : List Event) (checkout : Nat) (cluster : Name) :
    ((run history).down checkout cluster).vms =
      (run history).vms.filter fun vm => vm.owner ≠ some cluster := by
  refine List.filter_congr fun vm hv => ?_
  have iff := doomed_iff (run_sound history) checkout cluster hv
  cases hd : (run history).doomed checkout cluster vm.name <;> simp_all

/-- The rule is not met by a lab where nothing happens: here a VM goes and two stay. -/
example :
    let before := run [.up 0 "lab".toList ["m-1".toList] 9, .up 0 "lab-b".toList ["m-1".toList] 9,
      .launch "lab-x".toList]
    before.vms.length = 3 ∧ (before.down 1 "lab".toList).vms.length = 2 := by decide

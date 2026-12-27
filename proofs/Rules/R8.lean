/-!
R8: Provisioning installs nothing when two nodes share an address or a node has none.

The words come from VISION.md and docs/provisioning-without-bamboo.md. The code this describes is
`inventory.py`, `multipass.lan_ip` and the order of stages in `provision.py`. `install.py` alone,
which is `make addons`, keeps the rule too. proofs/cases/R8.sh runs both on the cases in R8.txt.
-/

/-- A VM of the cluster, with every address the backend reports for it, in its order. -/
structure Node where
  name : String
  reported : List String

/-- The pod network, which the host cannot reach. -/
def podNetwork : String := "10.244."

/-- The address the host reaches the node at, if it has one. -/
def address (node : Node) : Option String :=
  match node.reported.find? (fun ip => !ip.startsWith podNetwork) with
  | some "" => none
  | found => found

def lacksAddress (nodes : List Node) : Bool :=
  nodes.any fun node => (address node).isNone

def sharesAddress : List Node → Bool
  | [] => false
  | node :: rest => rest.any (fun other => address other == address node) || sharesAddress rest

inductive Outcome where
  | noAddress
  | noNodes
  | shared
  | installs (nodes : List Node)

/-- What provisioning does once the VMs exist. -/
def provision (nodes : List Node) : Outcome :=
  if lacksAddress nodes then .noAddress
  else if nodes.isEmpty then .noNodes
  else if sharesAddress nodes then .shared
  else .installs nodes

/-- The nodes something is installed on. -/
def installedOn : Outcome → List Node
  | .installs nodes => nodes
  | _ => []

theorem sharesAddress_iff (nodes : List Node) :
    sharesAddress nodes = false ↔ nodes.Pairwise (fun a b => address a ≠ address b) := by
  induction nodes with
  | nil => simp [sharesAddress]
  | cons node rest ih =>
    simp only [sharesAddress, Bool.or_eq_false_iff, ih, List.pairwise_cons, List.any_eq_false,
      beq_iff_eq]
    constructor
    · rintro ⟨h, t⟩; exact ⟨fun b hb e => h b hb e.symm, t⟩
    · rintro ⟨h, t⟩; exact ⟨fun b hb e => h b hb e.symm, t⟩

theorem R8 (nodes : List Node)
    (bad : (∃ node ∈ nodes, address node = none) ∨
      ¬ nodes.Pairwise (fun a b => address a ≠ address b)) :
    installedOn (provision nodes) = [] := by
  unfold provision
  split
  · rfl
  · rename_i lacks
    split
    · rfl
    · split
      · rfl
      · rename_i shares
        exfalso
        rcases bad with ⟨node, mem, none⟩ | notDistinct
        · exact lacks (by simp only [lacksAddress, List.any_eq_true]; exact ⟨node, mem, by simp [none]⟩)
        · exact notDistinct ((sharesAddress_iff nodes).mp (by simpa using shares))

/-- The rule is not kept by refusing everything: a sound cluster is installed on every node. -/
theorem sound_cluster_installs (nodes : List Node) (some_node : nodes ≠ [])
    (addressed : ∀ node ∈ nodes, address node ≠ none)
    (distinct : nodes.Pairwise (fun a b => address a ≠ address b)) :
    installedOn (provision nodes) = nodes := by
  have lacks : lacksAddress nodes = false := by
    simp only [lacksAddress, List.any_eq_false, Option.isNone_iff_eq_none]
    exact addressed
  simp [provision, lacks, some_node, (sharesAddress_iff nodes).mpr distinct, installedOn]

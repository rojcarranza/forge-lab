import Rules.R7

/-!
R6: A cluster's info file, which Git tracks, never holds a password or token.

The words come from VISION.md and .claude/rules/cluster-configs.md. The code this describes is
`provision.py`, `registry.py`, `credentials.py`, `site.yml` and the task of each role that reports
what it installed; proofs/cases/R6.sh runs that code on the cases in R6.txt.

"Never holds" is stated as: the file is the same text whatever the cluster's passwords are. So
nothing in it, whole, in part or encoded, comes from one.

Passwords here are the ones the lab makes. A key that someone adds to the credentials file by hand
under the name of a setting is not described.
-/

/-- Every key the lab makes a password or token for. -/
def passwordKeys : List String := ["keycloak", "splunk"].flatMap needs

/-- A piece of a value a role reports. A variable is any the playbook can read, and it is given the
passwords, so a role that reports one is a role that can be written down here. -/
inductive Piece where
  | text (words : String)
  | var (name : String)
  /-- The address of the first node with this role. -/
  | address (role : String)

/-- A reported component: its fields in the order the file has them. -/
abbrev Component := List (String × List Piece)

open Piece in
/-- What the roles report for a cluster type or a technology. -/
def reports : String → List Component
  | "k8s" => [
      [("name", [text "kubernetes"]), ("version", [var "k8s_version"])],
      [("name", [text "containerd"])],
      [("name", [text "flannel"]), ("version", [text "latest"])],
      [("name", [text "k9s"]), ("version", [var "k8s_k9s_version"])],
      [("name", [text "local-path-provisioner"]), ("version", [var "k8s_local_path_version"])]]
  | "dcos" => [[("name", [text "dcos"]), ("version", [var "dcos_version"])]]
  | "keycloak" => [[
      ("name", [text "keycloak"]),
      ("client_id", [var "keycloak_client_id"]),
      ("realm", [var "keycloak_realm"]),
      ("url", [text "http://", address "management", text ":", var "keycloak_node_port"]),
      ("version", [var "keycloak_version"])]]
  | "hdfs" => [[
      ("name", [text "hdfs"]),
      ("namenode", [text "hdfs://", address "hdfs-namenode", text ":", var "hdfs_namenode_port"]),
      ("ui", [text "http://", address "hdfs-namenode", text ":", var "hdfs_ui_port"]),
      ("version", [var "hdfs_version"])]]
  | "opensearch" => [[
      ("name", [text "opensearch"]),
      ("ui", [text "http://", address "opensearch-master", text ":", var "opensearch_dashboards_port"]),
      ("url", [text "http://", address "opensearch-master", text ":", var "opensearch_http_port"]),
      ("version", [var "opensearch_version"])]]
  | "splunk" => [[
      ("name", [text "splunk"]),
      ("ui", [text "http://", address "splunk-search-head", text ":", var "splunk_web_port"]),
      ("url", [text "https://", address "splunk-search-head", text ":", var "splunk_mgmt_port"]),
      ("version", [var "splunk_version"])]]
  | _ => []

structure Node where
  name : String
  role : String
  ip : String
  cpu : String
  mem : String
  disk : String

structure Cluster where
  name : String
  type : String
  provisionedAt : String
  nodes : List Node
  technologies : List String

/-- A variable's value in the playbook. The passwords are passed on the command, so they win over a
setting of the same name. -/
def value (settings : String → String) (passwords : Passwords) (name : String) : String :=
  (passwords.lookup name).getD (settings name)

def say (cluster : Cluster) (settings : String → String) (passwords : Passwords) : Piece → String
  | .text words => words
  | .var name => value settings passwords name
  | .address role => ((cluster.nodes.find? (·.role == role)).map (·.ip)).getD ""

def componentLines (cluster : Cluster) (settings : String → String) (passwords : Passwords)
    (component : Component) : List String :=
  component.map fun (field, pieces) =>
    let start := if field == "name" then "  - " else "    "
    s!"{start}{field}: {String.join (pieces.map (say cluster settings passwords))}"

def nodeLines (node : Node) : List String :=
  [s!"  - name: {node.name}", s!"    role: {node.role}", s!"    ip: {node.ip}",
    s!"    cpu: {node.cpu}", s!"    mem: {node.mem}", s!"    disk: {node.disk}"]

/-- The info file's lines, after a playbook that was given these passwords. -/
def infoFile (cluster : Cluster) (settings : String → String) (passwords : Passwords) :
    List String :=
  [s!"cluster: {cluster.name}", s!"type: {cluster.type}",
    s!"provisioned_at: {cluster.provisionedAt}", "ssh:", "  user: ubuntu",
    "  key: ~/.forgelab/id_ed25519", s!"  example: ssh {cluster.name}-management-1", "nodes:"]
  ++ cluster.nodes.flatMap nodeLines
  ++ ["components:"]
  ++ ((cluster.type :: cluster.technologies).flatMap reports).flatMap
      (componentLines cluster settings passwords)
  ++ if passwords.isEmpty then [] else [s!"credentials: ~/.forgelab/{cluster.name}-credentials.yml"]

/-- The passwords of the cluster once provisioned: those it had and one made for each it lacked. -/
def provisioned (cluster : Cluster) (has : Passwords) (fresh : String → String) : Passwords :=
  has ++ minted has { technologies := cluster.technologies, addressed := true, saves := true, fresh }

/-- The variables a component reports. -/
def variables (component : Component) : List String :=
  component.flatMap fun (_, pieces) => pieces.filterMap fun
    | .var name => some name
    | _ => none

/-- No role reports a variable that holds a password. -/
theorem reports_no_password (thing : String) :
    ∀ component ∈ reports thing, ∀ name ∈ variables component, name ∉ passwordKeys := by
  unfold reports
  split <;> decide

theorem lookup_none {passwords : Passwords} {name : String}
    (absent : name ∉ passwords.map Prod.fst) : passwords.lookup name = none := by
  induction passwords with
  | nil => rfl
  | cons entry rest ih =>
    obtain ⟨key, password⟩ := entry
    simp only [List.map_cons, List.mem_cons, not_or] at absent
    have other : (name == key) = false := by simpa using absent.1
    simp [List.lookup_cons, other, ih absent.2]

/-- With passwords under the lab's own keys only, a component's lines are those of a cluster that has
none. -/
theorem component_says_no_password (cluster : Cluster) (settings : String → String)
    (passwords : Passwords) (ours : ∀ key ∈ passwords.map Prod.fst, key ∈ passwordKeys)
    (thing : String) (component : Component) (reported : component ∈ reports thing) :
    componentLines cluster settings passwords component = componentLines cluster settings [] component := by
  unfold componentLines
  apply List.map_congr_left
  intro entry inComponent
  have same : entry.2.map (say cluster settings passwords) = entry.2.map (say cluster settings []) := by
    apply List.map_congr_left
    intro piece inEntry
    cases piece with
    | text => rfl
    | address => rfl
    | var name =>
      have named : name ∈ variables component :=
        List.mem_flatMap.mpr ⟨entry, inComponent, List.mem_filterMap.mpr ⟨_, inEntry, rfl⟩⟩
      have free := reports_no_password thing component reported name named
      simp [say, value, lookup_none fun held => free (ours name held)]
  simp only [same]

theorem lookup_isNone_of_keys {has other : Passwords} (keys : has.map Prod.fst = other.map Prod.fst)
    (key : String) : (has.lookup key).isNone = (other.lookup key).isNone := by
  induction has generalizing other with
  | nil => cases other <;> simp_all
  | cons entry rest ih =>
    cases other with
    | nil => simp at keys
    | cons second others =>
      obtain ⟨name, one⟩ := entry
      obtain ⟨name', two⟩ := second
      simp only [List.map_cons, List.cons.injEq] at keys
      obtain ⟨rfl, tail⟩ := keys
      simp only [List.lookup_cons]
      split
      · rfl
      · exact ih tail

theorem provisioned_keys (cluster : Cluster) {has other : Passwords} (fresh newer : String → String)
    (keys : has.map Prod.fst = other.map Prod.fst) :
    (provisioned cluster has fresh).map Prod.fst = (provisioned cluster other newer).map Prod.fst := by
  simp [provisioned, minted, keys, Function.comp_def, lookup_isNone_of_keys keys]

theorem needs_are_ours (technology key : String) (needed : key ∈ needs technology) :
    key ∈ passwordKeys := by
  unfold needs at needed
  split at needed
  · exact List.mem_append_left _ needed
  · exact List.mem_append_right _ (List.mem_append_left _ needed)
  · cases needed

theorem provisioned_ours (cluster : Cluster) (has : Passwords) (fresh : String → String)
    (ours : ∀ key ∈ has.map Prod.fst, key ∈ passwordKeys) :
    ∀ key ∈ (provisioned cluster has fresh).map Prod.fst, key ∈ passwordKeys := by
  intro key held
  simp only [provisioned, minted, List.map_append, List.mem_append, List.map_map, List.mem_map,
    List.mem_filter, List.mem_flatMap, Function.comp_def] at held
  rcases held with held | ⟨_, ⟨⟨technology, _, needed⟩, _⟩, rfl⟩
  · exact ours key (by simpa using held)
  · exact needs_are_ours technology _ needed

/-- For every cluster and every setting: exchange each password it had for any other and make each
new one differently, and its info file is the same text. -/
theorem R6 (cluster : Cluster) (settings : String → String) (has other : Passwords)
    (fresh newer : String → String) (keys : has.map Prod.fst = other.map Prod.fst)
    (ours : ∀ key ∈ has.map Prod.fst, key ∈ passwordKeys) :
    infoFile cluster settings (provisioned cluster has fresh) =
      infoFile cluster settings (provisioned cluster other newer) := by
  have sameKeys := provisioned_keys cluster fresh newer keys
  have first := provisioned_ours cluster has fresh ours
  have second := provisioned_ours cluster other newer (keys ▸ ours)
  have noneOrSome : (provisioned cluster has fresh).isEmpty = (provisioned cluster other newer).isEmpty := by
    have := congrArg List.isEmpty sameKeys
    simpa using this
  have components (passwords : Passwords)
      (allOurs : ∀ key ∈ passwords.map Prod.fst, key ∈ passwordKeys) :
      ((cluster.type :: cluster.technologies).flatMap reports).flatMap
          (componentLines cluster settings passwords) =
        ((cluster.type :: cluster.technologies).flatMap reports).flatMap
          (componentLines cluster settings []) := by
    simp only [List.flatMap_def]
    congr 1
    apply List.map_congr_left
    intro component reported
    rw [← List.flatMap_def, List.mem_flatMap] at reported
    obtain ⟨thing, _, reported⟩ := reported
    exact component_says_no_password cluster settings passwords allOurs thing component reported
  unfold infoFile
  rw [components _ first, components _ second, noneOrSome]

/-- The playbook does read the passwords, so a role that reported one would put it in the file. -/
theorem playbook_reads_passwords (settings : String → String) (passwords : Passwords)
    (key password : String) (held : passwords.lookup key = some password) :
    value settings passwords key = password := by
  simp [value, held]

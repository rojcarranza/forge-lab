/-!
R7: A later install on the same cluster keeps every password the cluster already has.

The words come from VISION.md, docs/provisioning-without-bamboo.md and "Lost credentials file" in
docs/using-cluster-addons.md. The code this describes is `credentials.py` and `install.py`;
proofs/cases/R7.sh runs that code on the cases in R7.txt.

Each install here runs to its end, is refused, or stops because the credentials file cannot be saved,
as on a full disk. A computer that loses power during the save is not described.
-/

/-- A cluster's passwords, each under its key. -/
abbrev Passwords := List (String × String)

/-- The keys a technology needs a password for. One that is not named here needs none. -/
def needs : String → List String
  | "keycloak" => ["keycloak_admin_password", "keycloak_app_user_password"]
  | "splunk" => ["splunk_admin_password", "splunk_hec_token", "splunk_pass4symmkey"]
  | _ => []

/-- One run of the install stage. -/
structure Install where
  technologies : List String
  /-- Whether every node has an address of its own. Without that the install is refused. -/
  addressed : Bool
  /-- Whether the credentials file can be saved. Without that an install with a new password stops. -/
  saves : Bool
  /-- The new password this run would make for a key. -/
  fresh : String → String

/-- A new password for each key that is needed and has none. -/
def minted (has : Passwords) (run : Install) : Passwords :=
  ((run.technologies.flatMap needs).filter fun key => (has.lookup key).isNone).map
    fun key => (key, run.fresh key)

/-- What the run gives the playbook, if it starts it. -/
def given (has : Passwords) (run : Install) : Option Passwords :=
  if run.addressed && (run.saves || (minted has run).isEmpty) then some (has ++ minted has run)
  else none

/-- What the cluster has after the run. -/
def kept (has : Passwords) (run : Install) : Passwords :=
  (given has run).getD has

/-- What the cluster has after several runs, one after the other. -/
def keptAfter (has : Passwords) (runs : List Install) : Passwords :=
  runs.foldl kept has

theorem lookup_append (key : String) (first second : Passwords) :
    (first ++ second).lookup key = (first.lookup key).or (second.lookup key) := by
  induction first with
  | nil => simp
  | cons entry rest ih =>
    obtain ⟨name, value⟩ := entry
    simp only [List.cons_append, List.lookup_cons]
    split <;> simp [ih]

theorem given_keeps {has passwords : Passwords} {run : Install} {key password : String}
    (had : has.lookup key = some password) (starts : given has run = some passwords) :
    passwords.lookup key = some password := by
  unfold given at starts
  split at starts
  · cases starts; simp [lookup_append, had]
  · cases starts

theorem kept_keeps {has : Passwords} {run : Install} {key password : String}
    (had : has.lookup key = some password) : (kept has run).lookup key = some password := by
  unfold kept
  cases starts : given has run with
  | none => exact had
  | some passwords => exact given_keeps had starts

/-- After any installs, whatever each enables and whether it runs, is refused or cannot save, a password
the cluster had is still stored, and the next install gives the playbook that same password. -/
theorem R7 (has : Passwords) (runs : List Install) (key password : String)
    (had : has.lookup key = some password) :
    (keptAfter has runs).lookup key = some password ∧
      ∀ next passwords, given (keptAfter has runs) next = some passwords →
        passwords.lookup key = some password := by
  have stored : (keptAfter has runs).lookup key = some password := by
    unfold keptAfter
    induction runs generalizing has with
    | nil => exact had
    | cons run rest ih => exact ih (kept has run) (kept_keeps had)
  exact ⟨stored, fun _ _ starts => given_keeps stored starts⟩

/-- The rule is not kept by making no password: an install that starts has one for every key its
technologies need. A disk with no room stops only an install that has a new password to save. -/
theorem install_has_every_password (has : Passwords) (run : Install) (addressed : run.addressed = true)
    (saves : run.saves = true ∨ minted has run = []) (key : String) (needed : key ∈ run.technologies.flatMap needs) :
    ∃ passwords, given has run = some passwords ∧ (passwords.lookup key).isSome := by
  refine ⟨has ++ minted has run, by rcases saves with saves | saves <;> simp [given, addressed, saves], ?_⟩
  rw [lookup_append]
  cases had : has.lookup key with
  | some _ => simp
  | none =>
    simp only [Option.none_or, List.lookup_isSome_iff, minted, List.mem_map, List.mem_filter]
    exact ⟨(key, run.fresh key), ⟨key, ⟨needed, by simp [had]⟩, rfl⟩, by simp⟩

import Rules.R1

def event (text : String) : Option Event := do
  match text.splitOn ":" with
  | ["up", checkout, cluster, roles] => up checkout cluster roles "99"
  | ["up", checkout, cluster, roles, made] => up checkout cluster roles made
  | ["down", checkout, cluster] => some (.down (← checkout.toNat?) cluster.toList)
  | ["launch", name] => some (.launch name.toList)
  | ["erase", name] => some (.erase name.toList)
  -- The VM can still be recovered, so it counts as standing.
  | ["trash", _] => some (.erase [])
  | _ => none
where up checkout cluster roles made := do
  let roles := (roles.splitOn ",").map fun role => (role ++ "-1").toList
  some (.up (← checkout.toNat?) cluster.toList roles (← made.toNat?))

/-- The VMs left after the events on the line. -/
def answer (line : String) : String :=
  match (line.trimAscii.toString.splitOn " ").mapM event with
  | none => "unreadable case"
  | some events =>
    let names := (run events).vms.map (String.ofList ·.name)
    if names.isEmpty then "none" else " ".intercalate (names.mergeSort (· ≤ ·))

def main : IO Unit := do
  let input ← IO.getStdin
  repeat
    let line ← input.getLine
    if line.isEmpty then break
    IO.println (answer line)

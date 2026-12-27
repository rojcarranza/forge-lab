import Rules.R7

/-- Reads the passwords a cluster has: key=password pairs split by commas, or "none". -/
def passwords (text : String) : Passwords :=
  if text == "none" then [] else
    (text.splitOn ",").map fun pair =>
      match pair.splitOn "=" with
      | [key, password] => (key, password)
      | _ => (pair, "")

/-- Reads the install that comes `number`th: its technologies split by "+", "-" for none, with
"!" in front when a node has no address or "~" when the disk has no room to save. A password it makes is written as new and that number. -/
def install (number : Nat) (text : String) : Install :=
  let bad := text.startsWith "!"
  let full := text.startsWith "~"
  let names := if bad || full then (text.drop 1).toString else text
  { technologies := if names == "-" then [] else names.splitOn "+"
    addressed := !bad
    saves := !full
    fresh := fun _ => s!"new{number}" }

def say (has : Passwords) : String :=
  let sorted := has.mergeSort fun a b => a.1 ≤ b.1
  if has.isEmpty then "none" else ",".intercalate (sorted.map fun (key, password) => s!"{key}={password}")

def answers (has : Passwords) (number : Nat) : List String → List String
  | [] => []
  | text :: rest =>
    let run := install number text
    let gives := match given has run with
      | some passwords => s!"gives {say passwords}"
      | none => if run.addressed then "cannot save" else "refused"
    s!"{gives}; keeps {say (kept has run)}" :: answers (kept has run) (number + 1) rest

def answer (line : String) : String :=
  match line.splitOn " " with
  | has :: runs => " | ".intercalate (answers (passwords has) 1 runs)
  | [] => ""

def main : IO Unit := do
  let input ← IO.getStdin
  repeat
    let line ← input.getLine
    if line.isEmpty then break
    IO.println (answer line.trimAscii.toString)

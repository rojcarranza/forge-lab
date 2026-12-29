import Rules.R2

/-- Reads one run: the cluster name, the config it asks for, the programs installed, then the VMs
multipass lists. R2.py says what each word stands for. -/
def host (config tools : String) (listing : List String) : Host where
  config := config != "no-config"
  tools := tools == "all-tools"
  answers := listing ∉ [["fails"], ["fails-listing-none"], ["garbled"]]
  vms := if listing == ["none"] then [] else
    listing.map fun vm => vm.toList.filter (· != '~')

def why : Stop → String
  | .badName => "the name is not allowed"
  | .noConfig => "no config"
  | .missingTool => "a program is missing"
  | .noAnswer => "multipass gives no list"
  | .nameTaken => "the name has VMs"

def what : Change → String
  | .varFile => "writes the variables file"
  | .terraform => "starts terraform"

def answer (line : String) : String :=
  match line.splitOn " " with
  | cluster :: config :: tools :: listing =>
    let cluster := if cluster == "no-name" then [] else cluster.toList
    let result := provision (host config tools listing) cluster
    let changes := if result.changes.isEmpty then "changes nothing"
      else ", ".intercalate (result.changes.map what)
    match result.stopped with
    | some stop => s!"stops, {why stop}: {changes}"
    | none => s!"goes on: {changes}"
  | _ => "unreadable case"

def main : IO Unit := do
  let input ← IO.getStdin
  repeat
    let line ← input.getLine
    if line.isEmpty then break
    IO.println (answer line.trimAscii.toString)

import Rules.R6

/-- The nodes each technology is given in the cases, and how many. -/
def nodesOf : String → List (String × Nat)
  | "hdfs" => [("hdfs-namenode", 1), ("hdfs-datanode", 2)]
  | "opensearch" => [("opensearch-master", 1)]
  | "splunk" => [("splunk-cluster-manager", 1), ("splunk-indexer", 2), ("splunk-search-head", 1)]
  | _ => []

/-- The lab named lab1, with addresses counted up from 192.168.252.10. -/
def cluster (type : String) (technologies : List String) : Cluster :=
  let roles := [("management", 1), ("compute", 1)] ++ technologies.flatMap nodesOf
  let named := roles.flatMap fun (role, count) => (List.range count).map fun n => (role, n + 1)
  { name := "lab1", type, technologies, provisionedAt := "now"
    nodes := named.zipIdx.map fun ((role, n), at_) =>
      { name := s!"lab1-{role}-{n}", role, ip := s!"192.168.252.{at_ + 10}"
        cpu := "2", mem := "4G", disk := "20G" } }

/-- Reads saved passwords: key=password pairs split by commas, or "none". -/
def saved (text : String) : Passwords :=
  if text == "none" then [] else
    (text.splitOn ",").map fun pair =>
      match pair.splitOn "=" with
      | [key, password] => (key, password)
      | _ => (pair, "")

/-- A line is the cluster's type, its technologies split by "+" or "-" for none, the passwords saved
before the first run, and those saved before the second. A setting's value is its own name. -/
def answer (line : String) : String :=
  match line.splitOn " " with
  | [type, names, first, second] =>
    let lab := cluster type (if names == "-" then [] else names.splitOn "+")
    let file has made := infoFile lab id (provisioned lab (saved has) fun key => s!"{made} {key}")
    let same := if file first "one" == file second "other" then "same" else "differs"
    s!"{" | ".intercalate (file first "one")} | {same} with other passwords"
  | _ => "not a case"

def main : IO Unit := do
  let input ← IO.getStdin
  repeat
    let line ← input.getLine
    if line.isEmpty then break
    IO.println (answer line.trimAscii.toString)

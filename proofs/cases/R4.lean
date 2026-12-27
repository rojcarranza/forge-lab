import Rules.R4

/-- Reads "compute=2". -/
def role (word : String) : Role :=
  match word.splitOn "=" with
  | [name, count] => { name, count := count.toNat! }
  | _ => panic! s!"not a role: {word}"

/-- Reads "+hdfs:namenode=1,datanode=2", or "-hdfs:..." for a disabled technology, or "+keycloak"
for one without nodes. -/
def technology (word : String) : Technology :=
  let (name, nodes) := match (word.drop 1).toString.splitOn ":" with
    | [name, nodes] => (name, (nodes.splitOn ",").map role)
    | _ => ((word.drop 1).toString, [])
  { name, enabled := word.startsWith "+", nodes }

/-- Reads one cluster: its nodes, its technologies, then the VMs multipass leaves out. -/
def answer (line : String) : String :=
  let (config, absent) := match line.splitOn " without " with
    | [config, absent] => (config.splitOn " ", absent.splitOn " ")
    | _ => (line.splitOn " ", [])
  let (technologies, nodes) := config.partition fun word => word.startsWith "+" || word.startsWith "-"
  let config : Config := { clusterNodes := nodes.map role, technologies := technologies.map technology }
  let installs := match installedOn "lab1" config (!absent.contains ·) with
    | [] => "installs nothing"
    | vms => "installs on " ++ " ".intercalate vms
  s!"builds {" ".intercalate (asked "lab1" config)}; {installs}"

def main : IO Unit := do
  let input ← IO.getStdin
  repeat
    let line ← input.getLine
    if line.isEmpty then break
    IO.println (answer line.trimAscii.toString)

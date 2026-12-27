import Rules.R8

/-- Reads one cluster: nodes split by spaces, a node's reported addresses by commas, "-" for a node
that reports none, and "none" for a cluster with no VM. -/
def cluster (line : String) : List Node :=
  if line == "none" then [] else
    (line.splitOn " ").map fun node =>
      { name := node, reported := if node == "-" then [] else node.splitOn "," }

def answer (line : String) : String :=
  match provision (cluster line) with
  | .noAddress => "refused: a node has no address"
  | .noNodes => "refused: no nodes"
  | .shared => "refused: a shared address"
  | .installs nodes => "installs on " ++ " ".intercalate (nodes.filterMap address)

def main : IO Unit := do
  let input ← IO.getStdin
  repeat
    let line ← input.getLine
    if line.isEmpty then break
    IO.println (answer line.trimAscii.toString)

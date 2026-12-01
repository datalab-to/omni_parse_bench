"""One module per vendor. Each is a `harness.adapter.Parser` built on `harness.contract`: it sends a
`contract.Request` and receives a `contract.Call` (the raw answer, its `contract.Cost`, a job id), which
`Parser.parse` reads into the outputs."""

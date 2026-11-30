# Project case study

A reviewer has two short reliability notes and wants one report. The source reviews can run independently. The writer needs both reviews, and saving its output requires a human decision. If the process stops, the reviewer needs to know which work finished and whether saving the file was already attempted.

The original implementation tied progress to a sequence of agent stages. The reviewed candidate defines the dependency graph in trusted code and persists the workflow before scheduling it. The operator can inspect the graph, follow committed transitions and approve the proposed export. A bounded Python scheduler, one SQLite database and a loopback web interface fit the constraints of one operator on one machine. [Architecture](architecture.md) · [Baseline audit](INITIAL_AUDIT.md)

The difficult boundary is the file write. SQLite can commit task state and its matching journal event together. It cannot atomically include a filesystem write in that transaction. Recovery can rerun ordinary interrupted work within policy. For an interrupted sensitive effect, the operator inspects the outcome. The engine tests exercise a journal write failure after the effect and simultaneous approval requests. [Engine tests](../tests/test_engine.py)

In six saturated waves the engine admitted 96 runs, executed 480 tasks once in the observed workload and rejected six excess submissions. The audit used recorded attempt counts and a database integrity check. These counts describe the exercised workload. A separate process-level test kills the server during an ordinary attempt and resumes from a saved event cursor. [Load measurements](evidence/independent/load.json) · [Process test](../verification/test_system.py)

Model quality set the release boundary. On ten held-out cases, the native model finished every workflow and produced two complete answers. A later, more expensive verifier omitted still more evidence. The retained candidate serves as a supervised engineering demonstration. Human review covers missing as well as incorrect content. [Evaluation](EVALUATION_REPORT.md) · [Research decision](EXPERIMENTAL_LEARNINGS.md)

**Portfolio description.** AI-assisted Python orchestration prototype for a single local operator. A live dashboard exposes DAG execution, SQLite checkpoints, replayable events and approval-gated exports. Reproducible tests and separately scored model trials document both recovery behavior and evidence-selection failures. [Contribution disclosure](AI_ASSISTANCE.md)

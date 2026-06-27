# Architecture — Agentic AI System

## Overview

The Agentic AI System is a lightweight multi-agent orchestration framework built using **Python**, **FastAPI**, and **AsyncIO**. The system accepts a complex user request, decomposes it into dependency-aware tasks, executes them using specialized agents, streams intermediate progress to the client using **Server-Sent Events (SSE)**, and gracefully recovers from failures using retry logic.

Unlike frameworks such as LangChain or CrewAI, this project implements the orchestration layer manually to demonstrate a clear understanding of task scheduling, dependency management, asynchronous execution, batching, and inter-agent communication.

---

# High-Level Architecture

```
                           +----------------------+
                           |      Web Client      |
                           | (Browser / API User) |
                           +----------+-----------+
                                      |
                             POST /run (Query)
                                      |
                                      ▼
                     +-------------------------------+
                     |        FastAPI Server         |
                     |           app.py             |
                     +---------------+--------------+
                                     |
                                     ▼
                          +--------------------+
                          |      Planner       |
                          |   planner.py       |
                          +--------------------+
                                     |
                        Creates Ordered Task Graph
                                     |
                                     ▼
                  +------------------------------------+
                  |      Manual Batch Builder          |
                  |      utils/batching.py             |
                  +------------------------------------+
                                     |
                         Dependency-aware batches
                                     |
                                     ▼
                  +------------------------------------+
                  |        Orchestrator                |
                  |      orchestrator.py              |
                  +------------------------------------+
                                     |
          -------------------------------------------------------
          |                     |                     |           |
          ▼                     ▼                     ▼           ▼
 +----------------+   +----------------+   +----------------+  +----------------+
 | RetrieverAgent |   | AnalyzerAgent  |   |  WriterAgent   |  | ValidatorAgent |
 +----------------+   +----------------+   +----------------+  +----------------+
          |                     |                     |                  |
          ---------------------------------------------------------------
                                     |
                                     ▼
                          ExecutionState Queue
                           (asyncio.Queue)
                                     |
                                     ▼
                              SSE Streamer
                             streamer.py
                                     |
                                     ▼
                              Browser Updates
```

---

# Execution Flow

## Step 1 — User Request

The user submits a complex instruction through the web interface.

Example:

```
Research Tesla AI,
compare it with OpenAI,
write a LinkedIn post,
validate the report.
```

The request is sent to the FastAPI backend.

---

## Step 2 — Planning

The Planner sends the request to the LLM with a structured planning prompt.

Instead of generating the final answer directly, the model produces an ordered JSON task plan.

Example:

```
Task 1 → RETRIEVE Tesla AI

Task 2 → RETRIEVE OpenAI AI

Task 3 → ANALYZE comparison

Task 4 → WRITE report

Task 5 → VALIDATE report
```

Dependencies are converted into UUID references so tasks become an executable graph.

---

## Step 3 — Manual Batching

The planner output is passed to the batching module.

Unlike automatic schedulers, batching is implemented manually.

Algorithm:

1. Compute dependency level for every task.
2. Group tasks by dependency level.
3. Split groups into batches.
4. Execute one batch at a time.

Example

```
Batch 1

Retrieve Tesla

Retrieve OpenAI

↓

Batch 2

Analyze

↓

Batch 3

Writer

↓

Batch 4

Validator
```

This allows independent retrieval tasks to execute concurrently while preserving dependency correctness.

---

# Step 4 — Orchestration

The Orchestrator is responsible for the complete execution lifecycle.

Responsibilities include:

* dependency checking
* selecting the correct agent
* building context from previous task outputs
* scheduling concurrent tasks
* updating task states
* handling retries
* emitting progress updates

Each runnable batch is executed using

```
asyncio.gather(...)
```

allowing independent tasks to run simultaneously.

---

# Step 5 — Specialized Agents

Each task type is handled by its own agent.

## Retriever Agent

Purpose

* Gather factual information
* Perform research
* Simulate timeout failures

Output

```
Research summary
```

---

## Analyzer Agent

Purpose

* Read Retriever outputs
* Extract insights
* Compare information

Output

```
Analysis Report
```

---

## Writer Agent

Purpose

Generate a polished document using the analyzed information.

Output

```
Executive Report

LinkedIn Post

Summary
```

---

## Validator Agent

Purpose

Validate the generated report.

Checks include:

* report completeness
* formatting
* duplication
* report quality

Output

```
Validation Report

PASS / FAIL
```

---

# Execution State

Every request owns its own ExecutionState object.

It stores

* task list
* current status
* task results
* asyncio message queue

ExecutionState acts as the communication layer between the orchestrator and the SSE streamer.

---

# Streaming Architecture

Instead of waiting for the pipeline to finish, progress is streamed continuously.

```
Planner started

↓

Batch 1 started

↓

Retriever running

↓

Retriever completed

↓

Analyzer running

↓

Writer running

↓

Validator running

↓

DONE
```

The browser receives updates immediately using Server-Sent Events.

Benefits

* responsive UI
* live monitoring
* better debugging
* improved user experience

---

# Failure Handling

Failures are intentionally simulated in the Retriever Agent.

Example

```
Attempt 1

↓

TimeoutError

↓

Retry

↓

Attempt 2

↓

Success
```

Retry logic uses exponential backoff.

If all retries fail

```
Task

↓

FAILED

↓

Dependent tasks

↓

SKIPPED

↓

Independent batches continue
```

This prevents one failed task from crashing the entire pipeline.

---

# Concurrency Model

The project uses Python's native AsyncIO runtime.

```
Planner

↓

await

↓

Batch 1

↓

asyncio.gather()

↓

Retriever 1

Retriever 2

Retriever 3

↓

Batch Complete

↓

Analyzer

↓

Writer

↓

Validator
```

Only independent tasks execute concurrently.

Dependent tasks wait for prerequisite completion.

---

# Component Responsibilities

| Component       | Responsibility                                 |
| --------------- | ---------------------------------------------- |
| app.py          | API endpoints and request handling             |
| planner.py      | Converts user query into executable task graph |
| orchestrator.py | Executes tasks and manages dependencies        |
| batching.py     | Creates dependency-aware execution batches     |
| retriever.py    | Retrieves factual information                  |
| analyzer.py     | Produces analytical insights                   |
| writer.py       | Generates final report                         |
| validator.py    | Validates generated output                     |
| retry.py        | Automatic retry with exponential backoff       |
| state.py        | Shared execution state and message queue       |
| streamer.py     | Streams live updates using SSE                 |

---

# Design Decisions

### Manual Orchestration

The orchestration logic was implemented from scratch instead of relying on LangChain or CrewAI.

This provides complete visibility into scheduling, dependency resolution, batching, retries, and execution flow.

---

### Server-Sent Events

SSE was selected instead of WebSockets because communication is one-directional (server → client).

Benefits

* simpler implementation
* lower overhead
* ideal for progress streaming

---

### AsyncIO

AsyncIO enables concurrent execution without creating additional threads.

This is well suited for network-bound LLM requests.

---

### Modular Agents

Each agent has a single responsibility.

Advantages include

* easier testing
* better maintainability
* straightforward extensibility

Adding a new agent only requires implementing a new class and registering it in the orchestrator.

---

# Summary

The final system satisfies all assignment requirements by implementing:

* Multi-step task decomposition
* Multiple specialized AI agents
* Manual dependency-aware batching
* Asynchronous execution using AsyncIO
* Live progress streaming using SSE
* Graceful failure handling with retries
* Manual orchestration without black-box frameworks

The resulting architecture is modular, extensible, and demonstrates the internal mechanics of an agentic AI workflow rather than hiding them behind third-party abstractions.

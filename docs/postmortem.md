# Post-Mortem — Agentic AI System

## Project Overview

This project implements an **Agentic AI System** capable of accepting a complex user request, decomposing it into multiple dependent tasks, assigning those tasks to specialized agents, executing them asynchronously, streaming progress to the client, and recovering gracefully from failures.

The primary objective of this project was to build the orchestration logic manually without relying on agent frameworks such as LangChain or CrewAI. This required implementing custom task planning, dependency resolution, batching, retries, execution state management, and streaming.

---

# What Went Well

Several aspects of the implementation worked particularly well.

### Manual Orchestration

The orchestrator successfully coordinates the entire execution pipeline. Instead of delegating execution to an external framework, every task transition is handled explicitly.

This made the execution flow easier to debug and provided complete control over scheduling and dependency management.

---

### Dependency-aware Batching

Tasks are grouped into batches based on dependency levels rather than execution order alone.

Independent retrieval tasks execute concurrently while dependent tasks wait for prerequisite completion.

This significantly reduced total execution time compared to sequential execution.

---

### Modular Agent Design

Each agent has a single responsibility.

* Retriever Agent → Information gathering
* Analyzer Agent → Insight generation
* Writer Agent → Report generation
* Validator Agent → Quality assurance

This modular architecture makes the system easier to maintain and extend.

---

### Live Streaming

Using Server-Sent Events (SSE), users receive progress updates while the pipeline is executing.

Instead of waiting for the final report, users can observe:

* Planning
* Batch execution
* Retry attempts
* Agent completion
* Pipeline completion

This greatly improves transparency and user experience.

---

# Scaling Issue

The current implementation executes every pipeline within a single FastAPI process.

Although asynchronous execution improves concurrency, all LLM requests still compete for the same server resources.

Under heavy traffic, this design would become CPU and memory constrained.

### Proposed Solution

A production-ready architecture would separate orchestration from execution using distributed workers.

Possible improvements include:

* Redis as shared execution state
* Celery or RabbitMQ for background task queues
* Multiple worker processes
* Horizontal scaling across multiple machines

This would allow thousands of concurrent requests without blocking the API server.

---

# Design Change (In Hindsight)

If I were redesigning the system, I would replace the current in-memory `ExecutionState` with a persistent state store.

Currently:

* Task state exists only in memory.
* Restarting the server loses all execution history.
* Users cannot reconnect to an existing execution.

A better design would store task state in Redis or a database.

Benefits include:

* Resume interrupted executions
* Historical execution logs
* Better observability
* Fault tolerance
* Multi-instance deployment support

---

# Trade-Off 1

## Manual Orchestration vs Agent Frameworks

### Chosen

Manual orchestration using custom Python code.

### Advantages

* Complete visibility into execution flow
* Easier debugging
* Full control over scheduling
* Better understanding of internal mechanics
* Meets assignment requirements

### Disadvantages

* More boilerplate code
* Longer development time
* Additional maintenance effort

### Reasoning

The assignment explicitly discouraged black-box agent frameworks.

Implementing the orchestration manually demonstrates understanding of how agent systems work internally rather than relying on abstraction libraries.

---

# Trade-Off 2

## Local LLM (Ollama) vs Cloud API

### Chosen

Ollama running a local language model.

### Advantages

* No API costs
* Works offline
* Better privacy
* Easy local development

### Disadvantages

* Slower inference
* Limited model capability
* Higher local hardware usage

### Reasoning

A local model makes the project completely self-contained and reproducible without requiring external API keys or paid services.

---

# Challenges Faced

Several implementation challenges were encountered during development.

### Streaming

Designing a streaming architecture required coordinating asynchronous execution with Server-Sent Events.

The solution uses an `asyncio.Queue` to decouple execution from streaming.

---

### Dependency Management

Ensuring that tasks only execute after their prerequisites complete required implementing a dependency-aware batching algorithm rather than simple sequential execution.

---

### Failure Recovery

The retry mechanism required careful coordination between the retry decorator, orchestrator, and execution state.

A simulated timeout was added to demonstrate automatic recovery using exponential backoff.

---

# Future Improvements

Given additional development time, the following enhancements would be implemented:

* Web search integration for the Retriever Agent
* Persistent execution state using Redis
* Docker deployment
* Authentication and multi-user support
* Execution history dashboard
* Real-time task dependency visualization
* Dynamic agent registration
* Parallel execution across distributed workers
* Support for additional specialized agents

---

# Lessons Learned

Building the orchestration layer manually provided valuable insight into how agentic AI systems function internally.

Rather than relying on high-level frameworks, implementing planning, batching, retries, execution state, and streaming from scratch improved my understanding of:

* asynchronous programming
* dependency scheduling
* multi-agent coordination
* fault tolerance
* real-time streaming architectures

The project demonstrates that a production-style agent pipeline can be implemented using standard Python libraries while maintaining transparency, extensibility, and complete control over execution.

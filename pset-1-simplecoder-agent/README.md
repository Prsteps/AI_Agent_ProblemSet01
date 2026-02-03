# SimpleCoder — A ReAct-Style Coding Agent

This repository implements **SimpleCoder**, a CLI-based coding agent developed for **AI Agents @ Dartmouth College, Problem Set 1 – Part III**.  
SimpleCoder goes beyond a copilot-style assistant by autonomously planning tasks, navigating and modifying codebases, managing long-term context, and interacting with the filesystem through explicit tool use.

The agent is built around a **ReAct-style loop** and integrates modern agent techniques including tool calling, Retrieval-Augmented Generation (RAG), context management, and task planning.  
We demonstrate its capabilities by using SimpleCoder to build and iteratively refine a small Python-based text adventure game.

---

## Getting Started

### Installation

cd pset-1-simplecoder-agent
python -m venv .venv
source .venv/bin/activate
pip install -e .

## API Key
SimpleCoder uses Gemini models via LiteLLM. Before running, set your API key:
Example model used in this project: gemini-2.5-flash


For demo purposes, file-writing permissions can be enabled non-interactively:
export SIMPLECODER_ALLOW_WRITE=1

## Usage

Run SimpleCoder in interactive mode:

simplecoder --model "gemini/gemini-2.5-flash" --interactive --use-planning --use-rag

Example commands:

simplecoder "create a hello.py file"
simplecoder --use-rag "what does the main game loop do?"
simplecoder --use-planning "create a simple text adventure game"

## Demo Project

The demo_game/ directory contains a simple Python text adventure game generated and edited using SimpleCoder during the demo session.

Run the demo game with:

python demo_game/game.py

## Design Overview
### agent.py

The main agent logic is implemented as a ReAct loop.
At each iteration, the agent constructs a prompt containing the current task, optional planning state, retrieved code context, and tool descriptions. The model is constrained to output strict JSON, either specifying a tool invocation or a final response. Tool outputs are fed back into the context, allowing the agent to reason step-by-step and incrementally modify the codebase.

### tools.py

This module defines the agent’s interaction surface with the filesystem.
We implement tools for listing files, reading file contents, searching text, writing new files, and editing existing files. Each tool exposes a clear schema, ensuring structured tool calling and preventing implicit or untracked code modifications.

### rag.py

To support scalable code understanding, we implement Retrieval-Augmented Generation (RAG) over codebases.
Source files are parsed using Python’s AST to produce semantically meaningful chunks (e.g., functions and classes). These chunks are embedded and indexed, allowing the agent to retrieve only the most relevant code snippets instead of loading the entire codebase into the context window.

### context.py

This module manages long-running conversations under token constraints.
It tracks approximate token usage and automatically summarizes older interactions when a threshold is exceeded, while preserving the most recent k messages verbatim. This enables extended sessions without exceeding the model’s context limit.

### planner.py

The planner decomposes high-level user requests into a sequence of subtasks.
These subtasks provide structure for multi-step objectives, such as creating files and then refining functionality. The agent tracks subtask completion to guide progress toward the overall goal.

### permissions.py

This module enforces explicit user permissions for filesystem modifications.
Write and edit operations require approval, which can be granted interactively or persisted at the session level. This design balances safety with usability and prevents unintended side effects.
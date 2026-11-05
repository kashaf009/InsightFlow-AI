AI Agent Platform – Architecture Refactoring, Persistence, Memory & Unified Chat Experience

I want to fundamentally improve the architecture, workflow, and user experience of our existing AI Agent platform.

Before making changes, thoroughly inspect the existing codebase, frontend architecture, backend services, agent implementation, database schema, and current workflows.

Do not blindly rewrite the application. Understand the existing implementation first, identify architectural problems, and then implement the improvements while preserving existing functionality wherever possible.

The goal is to transform the application into an intelligent, persistent, conversational AI data analyst platform.

1. Complete State Persistence (Highest Priority)

Currently, the application does not properly persist frontend states and agent execution states.

I want complete state persistence across the entire application.

Frontend State Persistence

Every important frontend state must be saved and restored.

Examples:

* Uploaded documents and files.
* Currently selected documents.
* Active conversation.
* Chat messages.
* Current analysis status.
* Generated dashboards.
* Generated reports.
* User interaction states.
* Agent execution progress.
* Current workflow status.

If a user uploads a CSV, Excel, PDF, or another supported document and refreshes the browser, the application must restore the previous state.

The user should not have to upload the same document again.

Implement appropriate state management and backend persistence instead of relying exclusively on React state, localStorage, or sessionStorage.

Agent State Persistence

This is equally important.

The complete execution state of every agent must be persisted.

For example:

* Which agent is currently executing.
* Which tasks have been completed.
* Which tasks are pending.
* Which tasks failed.
* How much work has been completed.
* Current execution step.
* Previous execution steps.
* Agent outputs.
* Intermediate results.
* Execution timestamps.
* Errors and retry information.
* Overall workflow progress.

If the user refreshes the browser, closes the tab, or returns after several hours, the application must recover the agent’s previous execution state.

The agent should resume from the last successfully completed checkpoint rather than restarting the entire workflow.

Implement checkpoint-based execution and recovery.

Avoid duplicate task execution when recovering interrupted workflows.

2. Completely Redesign the User Workflow

Remove the existing separate workflow interfaces for:

* Datasets
* Data Cleaning
* Data Validation
* Data Analysis

I want a unified conversational experience.

There should be ONE primary interface where users interact with the AI agent.

New Workflow

Step 1: Unified Chat Interface

The user opens the application and interacts with an AI data analyst through a single chat interface.

The chat must support:

* Text messages.
* File uploads.
* Multiple file uploads.
* CSV files.
* Excel files.
* JSON files.
* PDF files.
* Other supported document formats.

The user should be able to upload files and provide instructions naturally.

Example:

“Analyze this sales dataset and identify monthly revenue trends, top-performing products, and customer behavior.”

The AI agent should automatically understand the request and determine the appropriate workflow.

Step 2: Autonomous Data Processing

After receiving the files, the agent should independently perform the required operations.

These operations should happen internally without requiring the user to navigate between different pages.

The agent should automatically:

1. Identify uploaded file formats.
2. Inspect file structures.
3. Extract relevant information.
4. Understand columns, data types, and relationships.
5. Detect missing values.
6. Detect duplicate records.
7. Identify inconsistent data.
8. Perform data cleaning when necessary.
9. Validate the processed data.
10. Perform exploratory data analysis (EDA).
11. Generate statistical insights.
12. Identify trends, patterns, and anomalies.
13. Generate meaningful conclusions.

The agent should decide which operations are necessary based on the uploaded files and the user’s instructions.

Do not force unnecessary cleaning or validation operations when the dataset is already clean.

Preserve original uploaded files and create separate processed versions.

3. Real-Time Agent Activity and Chat Streaming

The agent must communicate with the user throughout execution.

I do not want an agent that silently performs operations and only returns a final answer.

Implement real-time streaming.

The user should see updates such as:

* “I’ve received your file.”
* “I’m inspecting the dataset structure.”
* “I’ve identified 15 columns and 12,000 records.”
* “I’m checking for missing values and duplicate records.”
* “I’ve detected some inconsistencies.”
* “I’m cleaning the dataset.”
* “Data validation is complete.”
* “I’m performing exploratory data analysis.”
* “I’ve identified several important trends.”
* “Your analysis is ready.”

These messages should be generated dynamically based on actual execution events.

Do not hardcode fake progress messages.

Technical Requirements

Implement:

* Streaming AI responses.
* Real-time agent execution events.
* WebSocket or Server-Sent Events (SSE), depending on the existing architecture.
* Persistent execution event history.
* Real-time frontend updates.
* Reconnection support.
* Recovery after network interruptions.

The frontend must display the agent’s current activity, completed steps, and overall progress.

The agent should explain what it is doing in understandable language without exposing internal chain-of-thought or sensitive implementation details.

4. Human-in-the-Loop (HITL) After Analysis

Once the agent completes data processing and analysis, introduce a human-in-the-loop interaction.

The agent should not automatically generate dashboards and reports without user involvement.

Instead, it should first present a structured summary of the analysis.

For example:

“Your data analysis is complete!

I’ve processed 12,000 records and identified the following insights:

1. Revenue increased by 18% over the last quarter.
2. Product A generated the highest revenue.
3. Customer retention decreased by 7%.
4. Sales performance is highest in the northern region.

Your dataset has been successfully processed and analyzed.

Would you like me to create a dashboard or generate a detailed report?”

Provide clear user actions:

* Create Dashboard
* Generate Report
* Both
* Ask Follow-up Questions

The user should remain in control of the next steps.

Important

HITL interactions must also be persisted.

If the user refreshes the browser while the agent is waiting for approval, the application should restore the same state.

The agent must remember what it has already completed and wait for the user’s decision.

5. Dashboard Generation

Create a dedicated Dashboard page.

When the user selects “Create Dashboard”, the agent should:

1. Understand the analysis results.
2. Identify the most important KPIs.
3. Select appropriate visualizations.
4. Generate relevant charts.
5. Create meaningful dashboard layouts.
6. Add filters where appropriate.
7. Display analytical insights alongside visualizations.

The generated dashboard must be saved in the database.

Dashboard Requirements

* Dashboards must appear on the Dashboard page.
* Users should be able to access previously generated dashboards.
* Dashboards should remain available after refreshing or logging out.
* Users should be able to open individual dashboards.
* Support multiple dashboards.
* Associate dashboards with their respective projects, datasets, and conversations.
* Allow users to regenerate dashboards when necessary.

Do not generate random charts. Every visualization should be based on actual analytical results.

6. Report Generation

Create a dedicated Reports page.

When the user selects “Generate Report”, the agent should generate a structured analytical report.

The report should include:

* Executive Summary.
* Dataset Overview.
* Data Quality Summary.
* Data Cleaning Summary.
* Exploratory Data Analysis.
* Key Performance Indicators.
* Important Trends.
* Statistical Findings.
* Visualizations.
* Anomalies and Observations.
* Business Insights.
* Recommendations.
* Final Conclusion.

Report Requirements

* Save reports in the database.
* Display generated reports on the Reports page.
* Allow users to open previously generated reports.
* Support multiple reports.
* Associate reports with their conversations and analysis executions.
* Allow report regeneration.
* Support exporting reports to PDF.

Dashboard and report generation should be independent operations.

The user should be able to generate either one or both.

7. Implement Short-Term and Long-Term Memory

The agent should have a proper memory architecture.

I want two types of memory.

A. Short-Term Memory

Short-term memory should maintain the context of the current conversation and ongoing task.

It should remember:

* Recent messages.
* Uploaded files.
* Current analysis.
* Current execution state.
* Previous tool outputs.
* Pending user decisions.
* Intermediate findings.
* Current conversation context.

The agent should use this memory to maintain conversational continuity.

For example:

User: Analyze my sales dataset.

Agent: Analysis complete. Revenue increased by 18%.

User: Show me the regional breakdown.

The agent should understand that “the regional breakdown” refers to the previously analyzed sales dataset.

Implement appropriate context-window management and summarization so that long conversations do not exceed model context limits.

B. Long-Term Memory Using PostgreSQL

Implement persistent long-term memory using PostgreSQL.

The agent should retain useful information across conversations and sessions.

Examples:

* Previous analysis results.
* User preferences.
* Project information.
* Important dataset metadata.
* Previous dashboard configurations.
* Report history.
* Relevant conversation summaries.
* Important user instructions.

Use PostgreSQL as the primary persistent storage.

If the existing architecture supports pgvector, consider using it for semantic memory retrieval.

The memory system should support:

1. Memory creation.
2. Memory storage.
3. Memory retrieval.
4. Memory updating.
5. Memory summarization.
6. Memory relevance scoring.
7. Memory expiration for temporary information where appropriate.

Do not store every conversation message as permanent memory.

Distinguish between:

* Conversation history.
* Short-term working memory.
* Long-term semantic memory.
* Agent execution state.

These should have clearly defined responsibilities.

8. Backend Architecture and Database Design

Review the existing backend and implement a scalable architecture.

Ensure that all critical application data is persisted in PostgreSQL.

Consider the following entities and relationships:

Users

* User ID.
* Profile information.
* Preferences.

Projects

* Project ID.
* User ID.
* Project name.
* Creation date.

Conversations

* Conversation ID.
* User ID.
* Project ID.
* Conversation title.
* Created date.
* Updated date.

Messages

* Message ID.
* Conversation ID.
* Role.
* Message content.
* Attachments.
* Timestamp.

Uploaded Files

* File ID.
* User ID.
* Project ID.
* Conversation ID.
* Original filename.
* File type.
* Storage location.
* Upload status.
* Processing status.
* Metadata.

Agent Executions

* Execution ID.
* Conversation ID.
* Execution status.
* Current step.
* Progress.
* Start time.
* Completion time.
* Error information.

Agent Tasks

* Task ID.
* Execution ID.
* Agent name.
* Task name.
* Task status.
* Input.
* Output.
* Start time.
* Completion time.

Execution Events

* Event ID.
* Execution ID.
* Event type.
* Event message.
* Event metadata.
* Timestamp.

Analysis Results

* Analysis ID.
* Execution ID.
* Dataset references.
* Analysis results.
* Insights.
* Metadata.

Dashboards

* Dashboard ID.
* User ID.
* Project ID.
* Analysis ID.
* Dashboard configuration.
* Created date.

Reports

* Report ID.
* User ID.
* Project ID.
* Analysis ID.
* Report content.
* Export location.
* Created date.

Agent Memories

* Memory ID.
* User ID.
* Memory type.
* Memory content.
* Embedding (if using pgvector).
* Importance score.
* Created date.
* Updated date.

This is a suggested logical schema, not a requirement to create every table exactly as written.

Inspect the existing database first and reuse or migrate existing structures where appropriate.

Implement proper foreign keys, indexes, transactions, and database migrations.

9. Agent Architecture Improvements

Review the current multi-agent architecture.

Make sure agents have clearly defined responsibilities.

A possible architecture:

Orchestrator Agent

* Understands user requests.
* Plans execution.
* Coordinates specialized agents.
* Tracks workflow progress.
* Handles interruptions and recovery.

File Processing Agent

* Identifies file formats.
* Extracts data.
* Inspects file structures.

Data Cleaning Agent

* Detects data quality problems.
* Performs cleaning.
* Preserves original data.

Data Validation Agent

* Checks data integrity.
* Validates transformations.
* Reports data quality issues.

Data Analysis Agent

* Performs EDA.
* Calculates statistics.
* Identifies trends and anomalies.
* Generates insights.

Dashboard Agent

* Creates dashboard configurations.
* Selects appropriate charts.
* Generates KPI visualizations.

Report Agent

* Generates structured analytical reports.
* Produces exportable documents.

These agents should work under a centralized orchestrator.

Do not expose all these agents as separate user-facing interfaces.

The user should experience one intelligent AI analyst through a single chat interface.

The orchestrator should dynamically decide which agents to invoke.

10. Frontend Architecture and Navigation

Simplify the application’s navigation.

Remove the separate user-facing pages for:

* Datasets.
* Data Cleaning.
* Data Validation.
* Analysis.

Replace the existing workflow with:

1. Chat – Primary conversational AI analyst interface.
2. Dashboards – All generated dashboards.
3. Reports – All generated reports.

The chat interface should support:

* File uploads.
* Streaming responses.
* Agent activity indicators.
* Execution progress.
* Analysis summaries.
* Human approval interactions.
* Dashboard and report creation actions.
* Conversation history.
* Restoring previous sessions.

Keep the interface clean, modern, responsive, and intuitive.

11. Reliability, Error Handling and Recovery

The application must handle real-world interruptions.

Implement:

* Persistent execution checkpoints.
* Automatic recovery after application restarts.
* Retry mechanisms for recoverable failures.
* Proper error reporting.
* Task-level failure tracking.
* Duplicate execution prevention.
* Background job management where appropriate.
* File processing status tracking.
* Database transaction safety.
* Network reconnection handling.

If an individual agent fails, the orchestrator should determine whether to retry, skip, or stop the workflow.

Previously completed tasks must not be unnecessarily repeated.

The user must be informed when an error occurs.

12. Security and Data Integrity

Ensure:

* Proper user-level data isolation.
* Authentication and authorization.
* Secure file storage.
* File type and size validation.
* Safe file processing.
* No unauthorized access to another user’s conversations or files.
* No accidental deletion of original uploaded files.
* Proper handling of sensitive information.

13. Implementation Strategy

Do not implement everything randomly or change multiple unrelated components without understanding their dependencies.

Follow these phases.

Phase 1: Existing Architecture Audit

* Inspect the complete frontend.
* Inspect backend services.
* Inspect current agent architecture.
* Inspect database schema.
* Identify state persistence problems.
* Identify workflow problems.
* Identify unnecessary components.
* Prepare an implementation plan.

Phase 2: Database and Persistence

* Design required database changes.
* Implement migrations.
* Persist conversations and messages.
* Persist uploaded files and metadata.
* Persist agent executions and tasks.
* Implement execution checkpoints.
* Implement recovery mechanisms.

Phase 3: Agent Workflow Refactoring

* Implement centralized orchestration.
* Integrate file processing.
* Integrate cleaning and validation.
* Integrate data analysis.
* Implement persistent execution tracking.
* Implement error handling and recovery.

Phase 4: Unified Chat Interface

* Remove unnecessary separate workflow interfaces.
* Build a unified chat interface.
* Implement file uploads.
* Implement streaming.
* Display real-time agent activity.
* Implement conversation restoration.

Phase 5: Memory Architecture

* Implement short-term memory.
* Implement long-term PostgreSQL memory.
* Implement conversation summarization.
* Implement relevant memory retrieval.

Phase 6: Human-in-the-Loop

* Implement analysis summaries.
* Implement user approval interactions.
* Persist pending approval states.
* Resume workflows after user decisions.

Phase 7: Dashboard and Reports

* Implement dashboard generation.
* Implement report generation.
* Persist generated artifacts.
* Build dedicated Dashboard and Reports pages.
* Implement PDF export.

Phase 8: Testing and Optimization

* Test file uploads.
* Test browser refresh recovery.
* Test application restart recovery.
* Test agent interruption and resumption.
* Test multiple conversations.
* Test memory retrieval.
* Test HITL interactions.
* Test dashboard and report persistence.
* Test multiple users and data isolation.
* Fix all identified bugs.

14. Important Acceptance Criteria

The implementation will only be considered complete when the following scenarios work:

Scenario 1: File Persistence

1. User uploads a CSV.
2. Agent starts processing.
3. User refreshes the browser.
4. Previously uploaded file remains available.
5. Previous conversation is restored.

Scenario 2: Agent Recovery

1. User uploads a dataset.
2. Agent completes file inspection and data cleaning.
3. Application or browser is interrupted.
4. User returns.
5. Agent restores its previous execution state.
6. Agent continues from the last successful checkpoint.

Scenario 3: Real-Time Updates

1. User uploads a file.
2. Agent begins processing.
3. User sees live execution updates.
4. Each update reflects an actual backend execution event.
5. User can see completed and pending tasks.

Scenario 4: Human-in-the-Loop

1. Agent completes analysis.
2. Agent presents a summary.
3. Agent asks whether the user wants a dashboard or report.
4. User refreshes the browser.
5. The pending decision is restored.
6. User selects an action.
7. Agent continues accordingly.

Scenario 5: Dashboard Persistence

1. User requests dashboard generation.
2. Agent generates a dashboard.
3. Dashboard is saved in PostgreSQL.
4. Dashboard appears on the Dashboard page.
5. It remains accessible after refreshing or logging in again.

Scenario 6: Report Persistence

1. User requests a report.
2. Agent generates the report.
3. Report is saved.
4. Report appears on the Reports page.
5. User can reopen and export it.

Scenario 7: Long-Term Memory

1. User analyzes a dataset in one conversation.
2. User starts another conversation.
3. User asks about previously stored project information.
4. Agent retrieves relevant long-term memory.
5. Agent responds using the appropriate stored context.

15. Final Instructions

Follow these principles throughout implementation:

1. Inspect before modifying.
2. Preserve existing working functionality.
3. Do not introduce unnecessary architectural complexity.
4. Do not use frontend-only persistence for critical application state.
5. PostgreSQL should be the source of truth for persistent application and agent state.
6. File binaries should be stored using an appropriate persistent file-storage solution, with their metadata and references stored in PostgreSQL.
7. Implement actual streaming, not simulated streaming.
8. Implement actual agent progress tracking, not hardcoded progress percentages.
9. Do not restart completed tasks unnecessarily.
10. Ensure all agent operations are recoverable.
11. Maintain clean separation between frontend, backend, orchestration, and memory layers.
12. Write maintainable, modular, production-ready code.
13. Add proper logging and error handling.
14. Do not leave placeholder implementations or mock functionality.
15. Do not break existing authentication, authorization, or other working features.

Most importantly:

I want the final application to behave like a persistent AI data analyst.

A user should simply open a conversation, upload documents, describe what they want, and let the agent handle the entire process.

The agent should communicate its activities in real time, remember previous interactions, preserve its execution state, perform data processing and analysis autonomously, and involve the user before generating dashboards and reports.

The entire experience should feel like interacting with one intelligent AI analyst rather than operating multiple disconnected tools.

Start by auditing the existing codebase and presenting the implementation plan. Then implement the changes phase by phase, test each phase, and provide a final summary of modified files, database migrations, architectural changes, and completed functionality.
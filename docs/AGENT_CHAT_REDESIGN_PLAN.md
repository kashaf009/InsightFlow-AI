

# Agent Chat Interface Redesign Plan


## Goals
1. **Persistent State**: Save all frontend and agent state - uploaded documents, agent progress, conversation history
2. **Unified Chat Interface**: Replace separate datasets/cleaning/validation/analysis pages with a single chat interface
3. **Agent Autonomy**: Agent handles cleaning, validation, analysis end-to-end after file upload
4. **Human-in-the-Loop**: After analysis, agent gives brief summary and asks user if they want to create dashboard/reports
5. **Real-time Streaming**: Agent communicates what it's doing in real-time via chat streaming
6. **Memory**: Short-term memory (conversation context) and long-term memory (user preferences/history) stored in Postgres
7. **Dashboard/Report Integration**: Created dashboards appear on dashboard page, reports on report page

## Current Architecture Analysis

### Frontend
- add a chat interface from where user can uplode the doc , ask anaything , agent should work there only , all the process , steps , output should be shown there at real time, remove dataset and analysis and porject route keep dashborad and reports ,

- State management appears to be component-local or API-driven

### Backend
- Agent is bounded orchestrator with tool calling (max 8 calls)
- Uses LLM with registered tools
- Persists analysis runs, agent events
- No streaming/chunking responses
- Memory not explicitly implemented

### Database
- Tables: projects, datasets, dataset_versions, runs, cleaning_operations, analysis_results, dashboards, agent_events, exports
- Need to add conversation/chat tables for memory

## Proposed New Architecture

### 1. Database Schema Changes
New tables needed:
- `conversations` - chat sessions per project/user
- `messages` - individual messages with role (user/assistant/system), content, metadata
- `agent_memories` - long-term memories (preferences, insights learned)
- `agent_tasks` - track agent progress/state for resumability
- `agent_thoughts` - real-time agent thoughts/actions for streaming

### 2. Backend Changes

#### API Design
- `POST /api/v1/projects/{project_id}/chat/sessions` - create conversation
- `GET /api/v1/projects/{project_id}/chat/sessions` - list conversations
- `POST /api/v1/projects/{project_id}/chat/sessions/{session_id}/messages` - send message/upload file
- `GET /api/v1/projects/{project_id}/chat/sessions/{session_id}/stream` - SSE streaming endpoint
- `GET /api/v1/projects/{project_id}/chat/sessions/{session_id}/state` - get agent state/progress

#### Agent Redesign
- Make agent more autonomous - handle full pipeline
- Implement streaming responses (token by token + thought steps)
- Add memory system:
  - Short-term: recent messages in conversation context
  - Long-term: summarize and store important facts in agent_memories table
- Track progress/state in agent_tasks table
- After analysis completion, present summary and ask for dashboard/report creation
- Human-in-the-loop: wait for confirmation before creating dashboard/report

#### File Handling
- Upload directly in chat
- Agent auto-detects file type, validates, cleans if needed
- No separate upload/cleaning/validation UI needed

### 3. Frontend Changes

#### New Chat Interface
- Replace project dashboard with chat-first interface
- Single page: `/projects/[projectId]/chat` or make it the main view
- Components:
  - ChatMessageList - shows user/assistant messages with streaming
  - ChatInput - file upload + text input
  - AgentThoughtPanel - shows what agent is doing in real-time
  - ProgressIndicator - shows agent progress
  - MemoryIndicator - shows memories being used

#### State Persistence
- Save conversation ID in URL/localStorage
- Persist all messages
- Auto-resume agent tasks on page load
- Show agent progress if task in progress

#### Simplified Navigation
- Keep: Projects list, Chat (main), Dashboards, Reports
- Remove or redirect: datasets, cleaning, validation, analysis detail pages

## Implementation Plan

### Phase 1: Database Schema
1. Create migration for conversations, messages, agent_memories, agent_tasks, agent_thoughts
2. Add repositories for these tables
3. Update models

### Phase 2: Backend API & Streaming
1. Create chat endpoints
2. Implement SSE streaming
3. Add memory service (short-term + long-term)
4. Redesign agent for autonomy
5. Add agent state persistence

### Phase 3: Frontend Chat Interface
1. Create chat UI components
2. Implement streaming client
3. Add state persistence
4. Update routing

### Phase 4: Integration & Testing
1. Wire everything together
2. Test file upload flow
3. Test agent autonomy
4. Test human-in-the-loop
5. Test memory

## Migration Strategy
- Keep existing APIs for backward compatibility during transition
- Gradually migrate UI
- Can feature flag the new chat interface

## Notes
- Long-term memory in Postgres: store user preferences, common patterns, insights
- Short-term memory: last N messages in conversation context
- Agent should be transparent about actions
- Human confirmation required before creating dashboards/reports

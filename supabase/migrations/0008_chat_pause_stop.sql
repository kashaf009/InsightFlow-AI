-- InsightFlow AI: chat pause/stop task states.
--
-- Chat pause preserves the checkpointed task so it can be resumed later. Stop
-- ends the current run without deleting messages, uploads, or generated
-- artifacts. Both states are terminal for automatic recovery/claiming; only
-- explicit user action puts the task back into the queue.

alter table public.agent_tasks
  drop constraint if exists agent_tasks_status_check;
alter table public.agent_tasks
  add constraint agent_tasks_status_check
  check (status in (
    'pending',
    'running',
    'waiting_human',
    'paused',
    'completed',
    'failed',
    'cancelled',
    'stopped'
  ));

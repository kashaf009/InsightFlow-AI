"use client";

import React, { useState } from "react";

import type { BlogSession } from "@/lib/api/blog";

export function BlogSidebar({
  sessions,
  currentSessionId,
  onSelect,
  onNew,
  onDelete,
  busyId,
  open,
  onClose,
}: {
  sessions: BlogSession[];
  currentSessionId: string | null;
  onSelect: (sessionId: string) => void;
  onNew: () => void;
  onDelete: (sessionId: string) => void;
  busyId: string | null;
  open: boolean;
  onClose: () => void;
}) {
  const [confirmingId, setConfirmingId] = useState<string | null>(null);

  return (
    <aside
      aria-label="Article drafts"
      className={`ws-blog-sidebar ${open ? "ws-blog-sidebar--open" : ""}`}
    >
      <div className="flex items-center justify-between gap-2 border-b border-[#1b3d6b] px-4 py-3">
        <h2 className="font-display text-[15px] text-[#eef7ff]">Drafts</h2>
        <div className="flex items-center gap-1">
          <button
            aria-label="Start a new article draft"
            className="ws-btn3d ws-btn3d--ghost"
            onClick={onNew}
            type="button"
          >
            <span aria-hidden="true" className="ws-icon text-[16px]">
              add
            </span>
          </button>
          <button
            aria-label="Close drafts"
            className="ws-btn3d ws-btn3d--ghost lg:hidden"
            onClick={onClose}
            type="button"
          >
            <span aria-hidden="true" className="ws-icon text-[16px]">
              close
            </span>
          </button>
        </div>
      </div>

      <div className="flex flex-col gap-1 p-2">
        {sessions.length === 0 ? (
          <p className="px-2 py-4 text-[13px] text-[#7f9ab9]">No drafts yet.</p>
        ) : (
          sessions.map((session) => {
            const isActive = session.id === currentSessionId;
            const isConfirming = confirmingId === session.id;
            return (
              <div className="ws-blog-session" key={session.id}>
                <button
                  aria-current={isActive ? "true" : undefined}
                  className={`ws-blog-session-select ${isActive ? "ws-blog-session-select--active" : ""}`}
                  onClick={() => {
                    onSelect(session.id);
                    onClose();
                  }}
                  type="button"
                >
                  <span className="truncate text-[13px] text-[#b6c9e2]">
                    {session.title?.trim() || "Untitled draft"}
                  </span>
                  <span className="mt-0.5 block text-[11px] text-[#7f9ab9]">
                    {session.updated_at.slice(0, 10)}
                  </span>
                </button>
                {isConfirming ? (
                  <div className="flex items-center gap-1 px-2 pb-2" role="group">
                    <button
                      className="ws-btn3d ws-btn3d--danger"
                      disabled={busyId === session.id}
                      onClick={() => {
                        setConfirmingId(null);
                        onDelete(session.id);
                      }}
                      type="button"
                    >
                      Delete
                    </button>
                    <button
                      className="ws-btn3d ws-btn3d--ghost"
                      onClick={() => setConfirmingId(null)}
                      type="button"
                    >
                      Cancel
                    </button>
                  </div>
                ) : (
                  <button
                    aria-label={`Delete draft ${session.title || "Untitled draft"}`}
                    className="ws-blog-session-delete"
                    onClick={() => setConfirmingId(session.id)}
                    type="button"
                  >
                    <span aria-hidden="true" className="ws-icon text-[15px]">
                      delete
                    </span>
                  </button>
                )}
              </div>
            );
          })
        )}
      </div>
    </aside>
  );
}

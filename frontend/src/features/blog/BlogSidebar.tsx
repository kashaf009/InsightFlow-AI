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
      className={`ws-blog-sidebar border-blog-glow/10 bg-gradient-to-b from-[#091c3b]/95 to-[#051126]/95 backdrop-blur-2xl ${open ? "ws-blog-sidebar--open" : ""}`}
      data-blog-rail
    >
      <div className="flex items-center justify-between gap-2 border-b border-blog-glow/10 bg-blog-deep/40 px-4 py-3 backdrop-blur">
        <h2 className="font-display text-[17px] font-medium text-[#f4faff]">Drafts</h2>
        <div className="flex items-center gap-1">
          <button
            aria-label="Start a new article draft"
            className="ws-btn3d ws-btn3d--ghost !min-h-8 !w-8 !rounded-lg !p-0"
            data-blog-magnetic
            onClick={onNew}
            type="button"
          >
            <span aria-hidden="true" className="ws-icon text-[16px]">
              add
            </span>
          </button>
          <button
            aria-label="Close drafts"
            className="ws-btn3d ws-btn3d--ghost !min-h-8 !w-8 !rounded-lg !p-0 lg:hidden"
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
          <p className="px-2 py-4 text-[13px] text-blog-mist/70">No drafts yet.</p>
        ) : (
          sessions.map((session) => {
            const isActive = session.id === currentSessionId;
            const isConfirming = confirmingId === session.id;
            return (
              <div className="ws-blog-session rounded-xl" key={session.id}>
                <button
                  aria-current={isActive ? "true" : undefined}
                  className={`ws-blog-session-select !rounded-xl !px-3 !py-2.5 ${
                    isActive
                      ? "ws-blog-session-select--active !bg-gradient-to-r !from-[#0f4c7a]/75 !to-[#0f3a63]/30 !shadow-[inset_2px_0_0_#7dd3fc]"
                      : ""
                  }`}
                  onClick={() => {
                    onSelect(session.id);
                    onClose();
                  }}
                  type="button"
                >
                  <span className="truncate text-[13px] font-medium text-[#d8e8fa]">
                    {session.title?.trim() || "Untitled draft"}
                  </span>
                  <span className="mt-0.5 block text-[11px] text-blog-mist/70">
                    {session.updated_at.slice(0, 10)}
                  </span>
                </button>
                {isConfirming ? (
                  <div className="flex items-center gap-1 px-2 pb-2" role="group">
                    <button
                      className="ws-btn3d ws-btn3d--danger !rounded-lg !px-2.5 !py-1.5 text-[11px]"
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
                      className="ws-btn3d ws-btn3d--ghost !rounded-lg !px-2.5 !py-1.5 text-[11px]"
                      onClick={() => setConfirmingId(null)}
                      type="button"
                    >
                      Cancel
                    </button>
                  </div>
                ) : (
                  <button
                    aria-label={`Delete draft ${session.title || "Untitled draft"}`}
                    className="ws-blog-session-delete rounded-lg text-blog-mist/70 transition-colors hover:bg-red-400/10 hover:text-red-300 focus-visible:text-red-300"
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

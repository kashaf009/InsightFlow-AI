"use client";

import React from "react";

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
  return (
    <aside
      aria-label="Chat history"
      className={`ws-blog-sidebar border-blog-glow/10 bg-gradient-to-b from-[#091c3b]/95 to-[#051126]/95 backdrop-blur-2xl ${open ? "ws-blog-sidebar--open" : ""}`}
      data-blog-rail
    >
      <div className="flex items-center justify-between gap-2 border-b border-blog-glow/10 bg-blog-deep/40 px-4 py-3 backdrop-blur">
        <h2 className="font-display text-[17px] font-medium text-[#f4faff]">
          Chat history
        </h2>
        <div className="flex items-center gap-1">
          <button
            aria-label="Start a new chat"
            className="ws-btn3d ws-btn3d--ghost !min-h-8 !w-8 !rounded-lg !p-0"
            data-blog-magnetic
            onClick={onNew}
            title="New chat"
            type="button"
          >
            <span aria-hidden="true" className="ws-icon text-[16px]">
              add_comment
            </span>
          </button>
          <button
            aria-label="Close chat history"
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
          <p className="px-2 py-4 text-[13px] text-blog-mist/70">No chats yet.</p>
        ) : (
          sessions.map((session) => {
            const isActive = session.id === currentSessionId;
            const isDeleting = busyId === session.id;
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
                    {session.title?.trim() || "Untitled chat"}
                  </span>
                  <span className="mt-0.5 block text-[11px] text-blog-mist/70">
                    {session.updated_at.slice(0, 10)}
                  </span>
                </button>
                <button
                  aria-label={`Delete chat ${session.title || "Untitled chat"}`}
                  className="ws-blog-session-delete rounded-lg text-blog-mist/70 transition-colors hover:bg-red-400/10 hover:text-red-300 focus-visible:text-red-300 disabled:cursor-not-allowed disabled:opacity-50"
                  disabled={isDeleting}
                  onClick={() => onDelete(session.id)}
                  title="Delete chat"
                  type="button"
                >
                  <span aria-hidden="true" className="ws-icon text-[15px]">
                    {isDeleting ? "hourglass_top" : "delete"}
                  </span>
                </button>
              </div>
            );
          })
        )}
      </div>
    </aside>
  );
}

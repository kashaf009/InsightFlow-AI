"use client";

import { useEffect, type RefObject } from "react";

type GsapModule = typeof import("gsap");

/**
 * Workspace choreography: a short header/rail entrance, staggered reveals for
 * data cards, and a fine-pointer tilt on focal surfaces.
 *
 * GSAP is imported lazily so the server render and the Vitest node environment
 * never touch browser-only code. Everything is reverted on unmount and skipped
 * entirely when the visitor prefers reduced motion.
 */
export function useWorkspaceMotion(rootRef: RefObject<HTMLElement | null>) {
  useEffect(() => {
    const root = rootRef.current;
    if (!root || typeof window === "undefined") return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    let disposed = false;
    let cleanup: (() => void) | undefined;

    void import("gsap")
      .then((module) => {
        if (disposed) return;
        const gsap = (module.default ?? module) as GsapModule["default"];

        const context = gsap.context(() => {
          const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
          if (reduced) return;

          gsap.from("[data-ws-header]", {
            y: -18,
            opacity: 0,
            duration: 0.5,
            ease: "power2.out",
            clearProps: "transform,opacity",
          });
          gsap.from("[data-ws-rail]", {
            x: -22,
            opacity: 0,
            duration: 0.55,
            ease: "power3.out",
            clearProps: "transform,opacity",
          });
          gsap.from("[data-ws-nav-item]", {
            x: -12,
            opacity: 0,
            duration: 0.4,
            ease: "power2.out",
            stagger: 0.045,
            delay: 0.08,
            clearProps: "transform,opacity",
          });

          const seen = new WeakSet<Element>();
          const reveal = (element: Element, index = 0) => {
            if (!(element instanceof HTMLElement) || seen.has(element)) return;
            seen.add(element);
            gsap.from(element, {
              y: 18,
              opacity: 0,
              duration: 0.5,
              delay: Math.min(index, 7) * 0.035,
              ease: "power3.out",
              clearProps: "transform,opacity",
            });
          };

          root
            .querySelectorAll("[data-ws-reveal]")
            .forEach((element, index) => reveal(element, index));

          const tilts = new Map<HTMLElement, () => void>();
          const finePointer = window.matchMedia("(pointer: fine)").matches;

          const bindTilt = (element: HTMLElement) => {
            if (!finePointer || tilts.has(element)) return;
            gsap.set(element, { transformPerspective: 900 });
            element.style.transformStyle = "preserve-3d";

            const setRotateX = gsap.quickTo(element, "rotationX", {
              duration: 0.5,
              ease: "power3.out",
            });
            const setRotateY = gsap.quickTo(element, "rotationY", {
              duration: 0.5,
              ease: "power3.out",
            });
            const setX = gsap.quickTo(element, "x", {
              duration: 0.5,
              ease: "power3.out",
            });
            const setY = gsap.quickTo(element, "y", {
              duration: 0.5,
              ease: "power3.out",
            });

            const onMove = (event: PointerEvent) => {
              const rect = element.getBoundingClientRect();
              if (rect.width === 0 || rect.height === 0) return;
              const px = (event.clientX - rect.left) / rect.width - 0.5;
              const py = (event.clientY - rect.top) / rect.height - 0.5;
              setRotateX(-py * 3.6);
              setRotateY(px * 4.4);
              setX(px * 3.4);
              setY(py * 2.6);
              element.style.setProperty("--ws-glow-x", `${(px + 0.5) * 100}%`);
              element.style.setProperty("--ws-glow-y", `${(py + 0.5) * 100}%`);
            };

            const onLeave = () => {
              setRotateX(0);
              setRotateY(0);
              setX(0);
              setY(0);
            };

            element.addEventListener("pointermove", onMove);
            element.addEventListener("pointerleave", onLeave);
            tilts.set(element, () => {
              element.removeEventListener("pointermove", onMove);
              element.removeEventListener("pointerleave", onLeave);
              gsap.killTweensOf(element);
            });
          };

          root.querySelectorAll<HTMLElement>("[data-ws-tilt]").forEach(bindTilt);

          const observer = new MutationObserver((records) => {
            let index = 0;
            for (const record of records) {
              for (const node of Array.from(record.addedNodes)) {
                if (!(node instanceof HTMLElement)) continue;
                if (node.matches("[data-ws-reveal]")) reveal(node, index++);
                node
                  .querySelectorAll("[data-ws-reveal]")
                  .forEach((element) => reveal(element, index++));
                if (node.matches("[data-ws-tilt]")) bindTilt(node);
                node.querySelectorAll<HTMLElement>("[data-ws-tilt]").forEach(bindTilt);
              }
            }
          });
          observer.observe(root, { childList: true, subtree: true });

          cleanup = () => {
            observer.disconnect();
            tilts.forEach((unbind) => unbind());
          };
        }, root);

        const inner = cleanup;
        cleanup = () => {
          inner?.();
          context.revert();
        };
      })
      .catch(() => {
        // Motion is decorative; leave the static layout in place.
      });

    return () => {
      disposed = true;
      cleanup?.();
    };
  }, [rootRef]);
}

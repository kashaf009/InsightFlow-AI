"use client";

import { useEffect, useLayoutEffect, type RefObject } from "react";

type GsapModule = typeof import("gsap");

const useIsomorphicLayoutEffect =
  typeof window === "undefined" ? useEffect : useLayoutEffect;

/**
 * Article Studio choreography.
 *
 * A short header/rail entrance, a blurred page arrival, staggered reveals, and
 * a gentle magnetic pull on primary controls. GSAP is lazy-loaded so SSR and
 * Vitest never touch browser-only code. Everything reverts on unmount and the
 * whole system is skipped for reduced-motion visitors.
 */
export function useBlogMotion(rootRef: RefObject<HTMLElement | null>) {
  useIsomorphicLayoutEffect(() => {
    const root = rootRef.current;
    if (!root || typeof window === "undefined") return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    let disposed = false;
    let cleanup: (() => void) | undefined;

    // Hide entrance targets from the first paint. The class is removed in the
    // same task that GSAP sets its start values, so there is no visible jump.
    root.classList.add("blog-motion-pending");

    void import("gsap")
      .then((module) => {
        if (disposed) {
          root.classList.remove("blog-motion-pending");
          return;
        }
        root.classList.remove("blog-motion-pending");
        const gsap = (module.default ?? module) as GsapModule["default"];
        let contextCleanup: (() => void) | undefined;

        const context = gsap.context(() => {
          gsap.from("[data-blog-header]", {
            y: -16,
            opacity: 0,
            duration: 0.5,
            ease: "power3.out",
            clearProps: "transform,opacity",
          });
          gsap.from("[data-blog-rail]", {
            x: -20,
            opacity: 0,
            duration: 0.55,
            ease: "power3.out",
            clearProps: "transform,opacity",
          });
          gsap.from("[data-blog-page]", {
            y: 14,
            filter: "blur(6px)",
            opacity: 0,
            duration: 0.62,
            delay: 0.04,
            ease: "power3.out",
            clearProps: "transform,opacity,filter",
          });

          const seen = new WeakSet<Element>();
          const reveal = (element: Element, index = 0) => {
            if (!(element instanceof HTMLElement) || seen.has(element)) return;
            seen.add(element);
            gsap.fromTo(
              element,
              { y: 16, opacity: 0 },
              {
                y: 0,
                opacity: 1,
                duration: 0.48,
                delay: Math.min(index, 8) * 0.035,
                ease: "power3.out",
                clearProps: "transform,opacity",
              },
            );
          };

          root
            .querySelectorAll("[data-blog-reveal], [data-ws-reveal]")
            .forEach((element, index) => reveal(element, index));

          const magnets = new Map<HTMLElement, () => void>();
          const finePointer = window.matchMedia("(pointer: fine)").matches;

          const bindMagnetic = (element: HTMLElement) => {
            if (!finePointer || magnets.has(element)) return;

            const setX = gsap.quickTo(element, "x", {
              duration: 0.38,
              ease: "power3.out",
            });
            const setY = gsap.quickTo(element, "y", {
              duration: 0.38,
              ease: "power3.out",
            });

            const onMove = (event: PointerEvent) => {
              const rect = element.getBoundingClientRect();
              if (rect.width === 0 || rect.height === 0) return;
              const px = (event.clientX - rect.left) / rect.width - 0.5;
              const py = (event.clientY - rect.top) / rect.height - 0.5;
              setX(px * 3);
              setY(py * 2);
            };
            const onLeave = () => {
              setX(0);
              setY(0);
            };

            element.addEventListener("pointermove", onMove);
            element.addEventListener("pointerleave", onLeave);
            magnets.set(element, () => {
              element.removeEventListener("pointermove", onMove);
              element.removeEventListener("pointerleave", onLeave);
              gsap.killTweensOf(element);
              gsap.set(element, { x: 0, y: 0 });
            });
          };

          root
            .querySelectorAll<HTMLElement>("[data-blog-magnetic]")
            .forEach(bindMagnetic);

          const observer = new MutationObserver((records) => {
            let index = 0;
            for (const record of records) {
              for (const node of Array.from(record.addedNodes)) {
                if (!(node instanceof HTMLElement)) continue;
                if (node.matches("[data-blog-reveal], [data-ws-reveal]")) {
                  reveal(node, index++);
                }
                node
                  .querySelectorAll("[data-blog-reveal], [data-ws-reveal]")
                  .forEach((element) => reveal(element, index++));
                if (node.matches("[data-blog-magnetic]")) bindMagnetic(node);
                node
                  .querySelectorAll<HTMLElement>("[data-blog-magnetic]")
                  .forEach(bindMagnetic);
              }
            }
          });
          observer.observe(root, { childList: true, subtree: true });

          contextCleanup = () => {
            observer.disconnect();
            magnets.forEach((unbind) => unbind());
          };
        }, root);

        cleanup = () => {
          contextCleanup?.();
          context.revert();
        };
      })
      .catch(() => {
        // Motion is decorative; reveal the static layout if the chunk fails.
        root.classList.remove("blog-motion-pending");
      });

    return () => {
      disposed = true;
      cleanup?.();
      root.classList.remove("blog-motion-pending");
    };
  }, [rootRef]);
}

"use client";

import React, { useEffect, useRef } from "react";

type Cleanup = () => void;

/**
 * A bounded, decorative 3D depth field for the executive band.
 *
 * Five thin plates recede in depth to give the dashboard a spatial opening
 * without encoding any value. The canvas is aria-hidden, pauses off-screen,
 * caps device pixel ratio and disposes every GPU resource on unmount.
 */
export function DashboardDepthField3D({
  accent = "#38bdf8",
  className,
}: {
  accent?: string;
  className?: string;
}) {
  const hostRef = useRef<HTMLSpanElement | null>(null);

  useEffect(() => {
    const host = hostRef.current;
    if (!host || typeof window === "undefined") return;

    let disposed = false;
    let cleanup: Cleanup | undefined;

    void import("three")
      .then((THREE) => {
        if (disposed) return;
        cleanup = createDepthField(THREE, host, accent);
      })
      .catch(() => {
        host.dataset.fallback = "true";
      });

    return () => {
      disposed = true;
      cleanup?.();
    };
  }, [accent]);

  return (
    <span
      aria-hidden="true"
      className={`ws-depth-field ${className ?? ""}`.trim()}
      ref={hostRef}
    />
  );
}

function createDepthField(
  THREE: typeof import("three"),
  host: HTMLSpanElement,
  accent: string,
): Cleanup {
  const prefersReducedMotion = window.matchMedia(
    "(prefers-reduced-motion: reduce)",
  ).matches;

  let renderer: import("three").WebGLRenderer;
  try {
    renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true });
  } catch {
    host.dataset.fallback = "true";
    return () => undefined;
  }

  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.setClearColor(0x000000, 0);
  renderer.domElement.className = "ws-depth-field-canvas";
  host.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(40, 1, 0.1, 30);
  camera.position.set(0, 1.15, 6.2);
  camera.lookAt(0, 0, 0);

  scene.add(new THREE.AmbientLight(0x244a75, 1.9));
  const key = new THREE.DirectionalLight(0x7dd3fc, 1.8);
  key.position.set(2.5, 4, 3);
  scene.add(key);
  const rim = new THREE.DirectionalLight(new THREE.Color(accent).getHex(), 1.1);
  rim.position.set(-3, -1, 2);
  scene.add(rim);

  const group = new THREE.Group();
  scene.add(group);

  const edgeMaterial = new THREE.LineBasicMaterial({
    color: new THREE.Color(accent),
    transparent: true,
    opacity: 0.5,
  });
  const geometry = new THREE.BoxGeometry(2.4, 0.045, 1.5);
  const plateMaterials: import("three").MeshStandardMaterial[] = [];

  for (let index = 0; index < 5; index += 1) {
    const material = new THREE.MeshStandardMaterial({
      color: index % 2 === 0 ? 0x0a2347 : 0x0d2b55,
      emissive: new THREE.Color(accent).getHex(),
      emissiveIntensity: 0.06 + index * 0.012,
      metalness: 0.45,
      roughness: 0.42,
      transparent: true,
      opacity: 0.92 - index * 0.08,
    });
    plateMaterials.push(material);
    const plate = new THREE.Mesh(geometry, material);
    plate.position.set(-0.9 + index * 0.45, -0.5 + index * 0.24, -1.4 + index * 0.55);
    plate.rotation.y = -0.28;
    plate.add(new THREE.LineSegments(new THREE.EdgesGeometry(geometry), edgeMaterial));
    group.add(plate);
  }

  const clock = new THREE.Clock();
  const pointer = { x: 0, y: 0 };
  const smooth = { x: 0, y: 0 };
  let raf = 0;
  let running = false;

  const onPointerMove = (event: PointerEvent) => {
    pointer.x = (event.clientX / window.innerWidth) * 2 - 1;
    pointer.y = (event.clientY / window.innerHeight) * 2 - 1;
  };

  const pose = (elapsed: number) => {
    group.rotation.y = -0.38 + Math.sin(elapsed * 0.22) * 0.08 + smooth.x * 0.16;
    group.rotation.x = 0.1 + Math.sin(elapsed * 0.18) * 0.04 + smooth.y * 0.1;
    plateMaterials.forEach((material, index) => {
      material.emissiveIntensity =
        0.06 + index * 0.012 + Math.sin(elapsed * 0.8 + index) * 0.015;
    });
  };

  const tick = () => {
    if (!running) return;
    smooth.x += (pointer.x - smooth.x) * 0.04;
    smooth.y += (pointer.y - smooth.y) * 0.04;
    pose(clock.getElapsedTime());
    renderer.render(scene, camera);
    raf = requestAnimationFrame(tick);
  };

  const start = () => {
    if (running || prefersReducedMotion) return;
    running = true;
    raf = requestAnimationFrame(tick);
  };

  const stop = () => {
    running = false;
    cancelAnimationFrame(raf);
  };

  const onVisibilityChange = () => {
    if (document.hidden) stop();
    else start();
  };

  const resize = () => {
    const width = Math.max(host.clientWidth, 1);
    const height = Math.max(host.clientHeight, 1);
    renderer.setSize(width, height, false);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
    if (prefersReducedMotion) {
      pose(0.8);
      renderer.render(scene, camera);
    }
  };

  const intersection = new IntersectionObserver(
    (entries) => {
      if (entries[0]?.isIntersecting) start();
      else stop();
    },
    { threshold: 0.2 },
  );
  intersection.observe(host);

  const resizeObserver = new ResizeObserver(resize);
  resizeObserver.observe(host);

  window.addEventListener("pointermove", onPointerMove, { passive: true });
  document.addEventListener("visibilitychange", onVisibilityChange);

  resize();
  if (prefersReducedMotion) {
    pose(0.8);
    renderer.render(scene, camera);
  } else {
    start();
  }

  return () => {
    stop();
    intersection.disconnect();
    resizeObserver.disconnect();
    window.removeEventListener("pointermove", onPointerMove);
    document.removeEventListener("visibilitychange", onVisibilityChange);

    scene.traverse((object) => {
      if (
        object instanceof THREE.Mesh ||
        object instanceof THREE.Line ||
        object instanceof THREE.Points
      ) {
        object.geometry.dispose();
        const material = object.material as
          | import("three").Material
          | import("three").Material[];
        if (Array.isArray(material)) material.forEach((entry) => entry.dispose());
        else material.dispose();
      }
    });
    geometry.dispose();
    edgeMaterial.dispose();
    plateMaterials.forEach((material) => material.dispose());
    scene.clear();
    renderer.dispose();
    renderer.forceContextLoss();
    if (renderer.domElement.parentNode === host) {
      host.removeChild(renderer.domElement);
    }
  };
}

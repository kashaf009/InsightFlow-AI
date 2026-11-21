"use client";

import React, { useEffect, useRef } from "react";

type EmblemVariant = "chat" | "dashboard" | "report" | "blog";
type Cleanup = () => void;

const glowTextureCache = new WeakMap<
  typeof import("three"),
  import("three").CanvasTexture
>();

/**
 * A small, bounded 3D emblem for workspace headers and empty states.
 *
 * Four variants share one navy/blue material language: a conversational data
 * core, a dashboard column stack, a report page stack, and an article page with
 * an orbiting idea spark. Each instance owns one canvas, pauses off-screen, and
 * disposes every geometry/material/texture.
 */
export function WorkspaceEmblem3D({
  variant,
  className,
}: {
  variant: EmblemVariant;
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
        cleanup = createEmblem(THREE, host, variant);
      })
      .catch(() => {
        host.dataset.fallback = "true";
      });

    return () => {
      disposed = true;
      cleanup?.();
    };
  }, [variant]);

  return (
    <span
      aria-hidden="true"
      className={`ws-emblem ${className ?? ""}`.trim()}
      data-variant={variant}
      ref={hostRef}
    />
  );
}

function createEmblem(
  THREE: typeof import("three"),
  host: HTMLSpanElement,
  variant: EmblemVariant,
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

  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.6));
  renderer.setClearColor(0x000000, 0);
  renderer.domElement.className = "ws-emblem-canvas";
  host.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(42, 1, 0.1, 24);
  camera.position.set(0, 0.1, 3.4);
  camera.lookAt(0, 0, 0);

  scene.add(new THREE.AmbientLight(0x2a4d79, 1.8));
  const key = new THREE.DirectionalLight(0x7dd3fc, 2.1);
  key.position.set(3, 5, 4);
  scene.add(key);
  const rim = new THREE.DirectionalLight(0x38bdf8, 1.1);
  rim.position.set(-4, -1, 2);
  scene.add(rim);

  const group = new THREE.Group();
  scene.add(group);

  const glowTexture = getGlowTexture(THREE);
  const glowMaterial = new THREE.SpriteMaterial({
    map: glowTexture,
    transparent: true,
    opacity: 0.3,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
  const glow = new THREE.Sprite(glowMaterial);
  glow.scale.setScalar(2.2);
  glow.position.set(0, -0.04, -0.5);
  group.add(glow);

  const orbitRigs: Array<{ spinner: import("three").Object3D; speed: number }> = [];
  const riseRigs: Array<{
    mesh: import("three").Mesh;
    material: import("three").MeshBasicMaterial;
    offset: number;
  }> = [];
  let spin = { baseY: 0, speedY: 0.28, speedX: 0.12 };

  const bodyMaterial = new THREE.MeshStandardMaterial({
    color: 0x10315c,
    metalness: 0.5,
    roughness: 0.3,
    emissive: 0x1d4e7e,
    emissiveIntensity: 0.55,
  });
  const edgeMaterial = new THREE.LineBasicMaterial({
    color: 0x7dd3fc,
    transparent: true,
    opacity: 0.68,
  });
  const nodeMaterial = new THREE.MeshBasicMaterial({ color: 0xbae6fd });

  if (variant === "chat") {
    const coreGeometry = new THREE.IcosahedronGeometry(0.66, 1);
    const core = new THREE.Mesh(coreGeometry, bodyMaterial);
    group.add(core);

    const wire = new THREE.Mesh(
      coreGeometry,
      new THREE.MeshBasicMaterial({
        color: 0x7dd3fc,
        wireframe: true,
        transparent: true,
        opacity: 0.34,
      }),
    );
    wire.scale.setScalar(1.12);
    group.add(wire);

    const ringGeometry = new THREE.TorusGeometry(0.98, 0.008, 8, 72);
    const ringMaterial = new THREE.MeshBasicMaterial({
      color: 0x38bdf8,
      transparent: true,
      opacity: 0.4,
    });
    const ring = new THREE.Mesh(ringGeometry, ringMaterial);
    ring.rotation.x = 1.2;
    group.add(ring);
    const ringTwo = new THREE.Mesh(ringGeometry, ringMaterial);
    ringTwo.rotation.set(0.55, 0, 0.8);
    group.add(ringTwo);

    const makeNode = (tilt: [number, number, number], speed: number) => {
      const frame = new THREE.Object3D();
      frame.rotation.set(tilt[0], tilt[1], tilt[2]);
      const spinner = new THREE.Object3D();
      const node = new THREE.Mesh(new THREE.SphereGeometry(0.045, 10, 10), nodeMaterial);
      node.position.x = 0.98;
      spinner.add(node);
      frame.add(spinner);
      group.add(frame);
      orbitRigs.push({ spinner, speed });
    };
    makeNode([1.2, 0, 0], 0.85);
    makeNode([0.55, 0, 0.8], -0.6);

    spin = { baseY: 0, speedY: 0.32, speedX: 0.12 };
  }

  if (variant === "dashboard") {
    const heights = [0.56, 1.04, 0.78];
    heights.forEach((height, index) => {
      const geometry = new THREE.BoxGeometry(0.24, height, 0.24);
      const column = new THREE.Mesh(geometry, bodyMaterial);
      column.position.set(-0.42 + index * 0.42, -0.52 + height / 2, 0);
      column.add(new THREE.LineSegments(new THREE.EdgesGeometry(geometry), edgeMaterial));
      group.add(column);
    });

    const baseGeometry = new THREE.TorusGeometry(0.82, 0.012, 8, 72);
    const base = new THREE.Mesh(baseGeometry, edgeMaterial);
    base.rotation.x = Math.PI / 2;
    base.position.y = -0.55;
    group.add(base);

    const plateGeometry = new THREE.CylinderGeometry(0.84, 0.84, 0.02, 48);
    const plate = new THREE.Mesh(
      plateGeometry,
      new THREE.MeshStandardMaterial({
        color: 0x08204a,
        metalness: 0.4,
        roughness: 0.4,
        transparent: true,
        opacity: 0.7,
      }),
    );
    plate.position.y = -0.56;
    group.add(plate);

    spin = { baseY: 0.5, speedY: 0.26, speedX: 0.04 };
  }

  if (variant === "report") {
    const pageGeometry = new THREE.BoxGeometry(0.86, 0.045, 0.62);
    const pageMaterial = new THREE.MeshStandardMaterial({
      color: 0x14335f,
      metalness: 0.32,
      roughness: 0.34,
      emissive: 0x1d4e7e,
      emissiveIntensity: 0.5,
    });

    for (let index = 0; index < 3; index += 1) {
      const page = new THREE.Mesh(pageGeometry, pageMaterial);
      page.position.set(-0.06 + index * 0.05, -0.18 + index * 0.11, 0.04 - index * 0.06);
      page.rotation.z = -0.06 + index * 0.04;
      page.add(
        new THREE.LineSegments(new THREE.EdgesGeometry(pageGeometry), edgeMaterial),
      );
      group.add(page);
    }

    for (let index = 0; index < 3; index += 1) {
      const material = new THREE.MeshBasicMaterial({
        color: 0x9fdcff,
        transparent: true,
      });
      const glyph = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.08, 0.08), material);
      glyph.position.set(-0.16 + index * 0.16, 0.38, 0.1);
      group.add(glyph);
      riseRigs.push({ mesh: glyph, material, offset: index * 0.33 });
    }

    spin = { baseY: 0.15, speedY: 0.2, speedX: 0.05 };
  }

  if (variant === "blog") {
    const pageGeometry = new THREE.BoxGeometry(0.92, 0.68, 0.045);
    const pageMaterial = new THREE.MeshStandardMaterial({
      color: 0x14335f,
      metalness: 0.34,
      roughness: 0.36,
      emissive: 0x1d4e7e,
      emissiveIntensity: 0.5,
    });
    const page = new THREE.Mesh(pageGeometry, pageMaterial);
    page.rotation.x = -0.12;
    page.add(new THREE.LineSegments(new THREE.EdgesGeometry(pageGeometry), edgeMaterial));
    group.add(page);

    const lineMaterial = new THREE.MeshBasicMaterial({
      color: 0x9fdcff,
      transparent: true,
      opacity: 0.8,
    });
    [0.62, 0.5, 0.66, 0.44].forEach((width, index) => {
      const line = new THREE.Mesh(
        new THREE.BoxGeometry(width, 0.025, 0.01),
        lineMaterial,
      );
      line.position.set(-0.08 + (0.66 - width) / 2, 0.18 - index * 0.12, 0.035);
      page.add(line);
    });
    const title = new THREE.Mesh(new THREE.BoxGeometry(0.74, 0.05, 0.01), nodeMaterial);
    title.position.set(-0.02, 0.33, 0.035);
    page.add(title);

    const frame = new THREE.Object3D();
    frame.rotation.x = 0.4;
    const spinner = new THREE.Object3D();
    const idea = new THREE.Mesh(new THREE.OctahedronGeometry(0.07), nodeMaterial);
    idea.position.x = 1.0;
    spinner.add(idea);
    frame.add(spinner);
    group.add(frame);
    orbitRigs.push({ spinner, speed: 0.7 });

    spin = { baseY: 0.2, speedY: 0.24, speedX: 0.06 };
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
    group.rotation.y = spin.baseY + elapsed * spin.speedY + smooth.x * 0.5;
    group.rotation.x = Math.sin(elapsed * 0.4) * spin.speedX + smooth.y * 0.22;
    glowMaterial.opacity = 0.26 + Math.sin(elapsed * 1.2) * 0.08;
    orbitRigs.forEach((rig) => {
      rig.spinner.rotation.z = elapsed * rig.speed;
    });
    riseRigs.forEach((rig) => {
      const progress = (elapsed * 0.2 + rig.offset) % 1;
      rig.mesh.position.y = 0.3 + progress * 0.7;
      rig.material.opacity = 1 - progress;
      rig.mesh.rotation.y = elapsed * 0.7 + rig.offset;
    });
  };

  const renderFrame = (elapsed: number) => {
    smooth.x += (pointer.x - smooth.x) * 0.055;
    smooth.y += (pointer.y - smooth.y) * 0.055;
    pose(elapsed);
    renderer.render(scene, camera);
  };

  const tick = () => {
    if (!running) return;
    renderFrame(clock.getElapsedTime());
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
      pose(0.6);
      renderer.render(scene, camera);
    }
  };

  const intersection = new IntersectionObserver(
    (entries) => {
      if (entries[0]?.isIntersecting) start();
      else stop();
    },
    { threshold: 0.25 },
  );
  intersection.observe(host);

  const resizeObserver = new ResizeObserver(resize);
  resizeObserver.observe(host);

  window.addEventListener("pointermove", onPointerMove, { passive: true });
  document.addEventListener("visibilitychange", onVisibilityChange);

  resize();
  if (prefersReducedMotion) {
    pose(0.6);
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
      if (object instanceof THREE.Sprite) {
        object.material.dispose();
        return;
      }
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
    scene.clear();
    renderer.dispose();
    renderer.forceContextLoss();
    if (renderer.domElement.parentNode === host) {
      host.removeChild(renderer.domElement);
    }
  };
}

function getGlowTexture(THREE: typeof import("three")): import("three").CanvasTexture {
  const cached = glowTextureCache.get(THREE);
  if (cached) return cached;

  const size = 96;
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const context = canvas.getContext("2d");
  if (context) {
    const gradient = context.createRadialGradient(
      size / 2,
      size / 2,
      0,
      size / 2,
      size / 2,
      size / 2,
    );
    gradient.addColorStop(0, "rgba(186, 230, 253, 0.55)");
    gradient.addColorStop(0.42, "rgba(56, 189, 248, 0.16)");
    gradient.addColorStop(1, "rgba(56, 189, 248, 0)");
    context.fillStyle = gradient;
    context.fillRect(0, 0, size, size);
  }

  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  glowTextureCache.set(THREE, texture);
  return texture;
}

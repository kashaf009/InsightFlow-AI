"use client";

import React, { useEffect, useRef } from "react";

type Cleanup = () => void;

/**
 * A quiet WebGL backdrop for the authenticated workspace.
 *
 * This deliberately uses fewer particles and a lower DPR than the marketing
 * hero scene: it sits behind dense product UI and must never compete with the
 * data. It renders one static frame when the visitor prefers reduced motion and
 * falls back to a CSS gradient if WebGL is unavailable.
 */
export function WorkspaceOcean() {
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const container = containerRef.current;
    if (!container || typeof window === "undefined") return;

    let disposed = false;
    let cleanup: Cleanup | undefined;

    void import("three")
      .then((THREE) => {
        if (disposed) return;
        cleanup = createScene(THREE, container);
      })
      .catch(() => {
        container.dataset.fallback = "true";
      });

    return () => {
      disposed = true;
      cleanup?.();
    };
  }, []);

  return <div aria-hidden="true" className="workspace-ocean" ref={containerRef} />;
}

function createScene(THREE: typeof import("three"), container: HTMLDivElement): Cleanup {
  const prefersReducedMotion = window.matchMedia(
    "(prefers-reduced-motion: reduce)",
  ).matches;

  let renderer: import("three").WebGLRenderer;
  try {
    renderer = new THREE.WebGLRenderer({
      alpha: true,
      antialias: false,
      powerPreference: "low-power",
    });
  } catch {
    container.dataset.fallback = "true";
    return () => undefined;
  }

  const disposals: Cleanup[] = [];
  const textures: import("three").Texture[] = [];
  const scene = new THREE.Scene();
  scene.fog = new THREE.FogExp2(0x020a1a, 0.062);

  const compact = window.innerWidth < 768;
  const camera = new THREE.PerspectiveCamera(
    54,
    window.innerWidth / Math.max(window.innerHeight, 1),
    0.1,
    60,
  );
  camera.position.set(0, 0.4, 8);
  camera.lookAt(0, 0, 0);

  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.25));
  renderer.setSize(window.innerWidth, window.innerHeight);
  renderer.setClearColor(0x000000, 0);
  renderer.domElement.className = "workspace-ocean-canvas";
  container.appendChild(renderer.domElement);

  const glowTexture = createRadialTexture(THREE, [
    [0, "rgba(186, 230, 253, 0.9)"],
    [0.4, "rgba(56, 189, 248, 0.24)"],
    [1, "rgba(56, 189, 248, 0)"],
  ]);
  textures.push(glowTexture);

  /* Marine snow ---------------------------------------------------- */
  const moteCount = compact ? 160 : 380;
  const positions = new Float32Array(moteCount * 3);
  const colors = new Float32Array(moteCount * 3);
  const speeds = new Float32Array(moteCount);
  const drift = new Float32Array(moteCount);
  const palette = [
    new THREE.Color(0xbae6fd),
    new THREE.Color(0x7dd3fc),
    new THREE.Color(0x38bdf8),
    new THREE.Color(0x1e40af),
  ];

  for (let index = 0; index < moteCount; index += 1) {
    positions[index * 3] = (Math.random() - 0.5) * 44;
    positions[index * 3 + 1] = (Math.random() - 0.5) * 30;
    positions[index * 3 + 2] = -18 + Math.random() * 24;

    const color = palette[Math.floor(Math.random() * palette.length)];
    const brightness = 0.35 + Math.random() * 0.55;
    colors[index * 3] = color.r * brightness;
    colors[index * 3 + 1] = color.g * brightness;
    colors[index * 3 + 2] = color.b * brightness;

    speeds[index] = 0.08 + Math.random() * 0.32;
    drift[index] = Math.random() * Math.PI * 2;
  }

  const moteGeometry = new THREE.BufferGeometry();
  moteGeometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  moteGeometry.setAttribute("color", new THREE.BufferAttribute(colors, 3));

  const moteMaterial = new THREE.PointsMaterial({
    map: glowTexture,
    size: compact ? 0.11 : 0.09,
    transparent: true,
    opacity: 0.6,
    depthWrite: false,
    vertexColors: true,
    blending: THREE.AdditiveBlending,
    sizeAttenuation: true,
  });
  const motes = new THREE.Points(moteGeometry, moteMaterial);
  scene.add(motes);

  disposals.push(() => {
    moteGeometry.dispose();
    moteMaterial.dispose();
  });

  /* Slow current lines --------------------------------------------- */
  const currentCount = 90;
  const currents: Array<{
    geometry: import("three").BufferGeometry;
    material: import("three").LineBasicMaterial;
    baseY: number;
    depth: number;
    phase: number;
    speed: number;
  }> = [];

  for (let layer = 0; layer < 2; layer += 1) {
    const linePositions = new Float32Array(currentCount * 3);
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.BufferAttribute(linePositions, 3));
    const material = new THREE.LineBasicMaterial({
      color: layer === 0 ? 0x38bdf8 : 0x7dd3fc,
      transparent: true,
      opacity: layer === 0 ? 0.14 : 0.1,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    scene.add(new THREE.Line(geometry, material));
    currents.push({
      geometry,
      material,
      baseY: -2.2 + layer * 2.6,
      depth: -10 + layer * 2.4,
      phase: layer * 2.1,
      speed: 0.28 + layer * 0.12,
    });
    disposals.push(() => {
      geometry.dispose();
      material.dispose();
    });
  }

  /* Bioluminescent orbs -------------------------------------------- */
  const orbDefinitions = [
    { x: 7.6, y: 2.4, z: -7, scale: 6.4, opacity: 0.2 },
    { x: -8.2, y: -3.6, z: -10, scale: 8.2, opacity: 0.14 },
  ];
  const orbs: Array<{ sprite: import("three").Sprite; baseY: number; scale: number }> =
    [];

  for (const definition of orbDefinitions) {
    const material = new THREE.SpriteMaterial({
      map: glowTexture,
      transparent: true,
      opacity: definition.opacity,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const sprite = new THREE.Sprite(material);
    sprite.position.set(definition.x, definition.y, definition.z);
    sprite.scale.setScalar(definition.scale);
    scene.add(sprite);
    orbs.push({ sprite, baseY: definition.y, scale: definition.scale });
    disposals.push(() => material.dispose());
  }

  /* Pointer parallax ----------------------------------------------- */
  const pointer = { x: 0, y: 0 };
  const smooth = { x: 0, y: 0 };
  const onPointerMove = (event: PointerEvent) => {
    pointer.x = (event.clientX / window.innerWidth) * 2 - 1;
    pointer.y = (event.clientY / window.innerHeight) * 2 - 1;
  };

  const clock = new THREE.Clock();
  let frame = 0;
  let running = false;

  const renderFrame = (elapsed: number) => {
    const attr = moteGeometry.getAttribute("position") as import("three").BufferAttribute;
    const array = attr.array as Float32Array;
    for (let index = 0; index < moteCount; index += 1) {
      const yIndex = index * 3 + 1;
      array[yIndex] += speeds[index] * 0.014;
      array[index * 3] += Math.sin(elapsed * 0.28 + drift[index]) * 0.0014;
      if (array[yIndex] > 15) array[yIndex] = -15;
    }
    attr.needsUpdate = true;

    currents.forEach((current) => {
      const currentAttr = current.geometry.getAttribute(
        "position",
      ) as import("three").BufferAttribute;
      const currentArray = currentAttr.array as Float32Array;
      for (let index = 0; index < currentCount; index += 1) {
        const ratio = index / (currentCount - 1);
        const x = -18 + ratio * 36;
        currentArray[index * 3] = x;
        currentArray[index * 3 + 1] =
          current.baseY +
          Math.sin(x * 0.3 + elapsed * current.speed + current.phase) * 0.5 +
          Math.sin(x * 0.11 - elapsed * 0.32) * 0.7;
        currentArray[index * 3 + 2] =
          current.depth + Math.sin(x * 0.18 + elapsed * 0.24) * 0.4;
      }
      currentAttr.needsUpdate = true;
    });

    smooth.x += (pointer.x - smooth.x) * 0.035;
    smooth.y += (pointer.y - smooth.y) * 0.035;
    camera.position.x = smooth.x * 0.55;
    camera.position.y = 0.4 - smooth.y * 0.4;
    camera.lookAt(smooth.x * 0.2, 0, -2);
    scene.rotation.z = Math.sin(elapsed * 0.04) * 0.004 + smooth.x * 0.003;

    orbs.forEach((orb, index) => {
      orb.sprite.position.y = orb.baseY + Math.sin(elapsed * 0.22 + index) * 0.3;
      orb.sprite.scale.setScalar(
        orb.scale * (1 + Math.sin(elapsed * 0.4 + index) * 0.04),
      );
    });

    renderer.render(scene, camera);
  };

  const tick = () => {
    if (!running) return;
    renderFrame(clock.getElapsedTime());
    frame = requestAnimationFrame(tick);
  };

  const start = () => {
    if (running || prefersReducedMotion) return;
    running = true;
    frame = requestAnimationFrame(tick);
  };

  const stop = () => {
    running = false;
    cancelAnimationFrame(frame);
  };

  const onVisibilityChange = () => {
    if (document.hidden) stop();
    else start();
  };

  const onResize = () => {
    camera.aspect = window.innerWidth / Math.max(window.innerHeight, 1);
    camera.updateProjectionMatrix();
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.25));
    renderer.setSize(window.innerWidth, window.innerHeight);
    if (prefersReducedMotion) renderFrame(0);
  };

  window.addEventListener("pointermove", onPointerMove, { passive: true });
  window.addEventListener("resize", onResize);
  document.addEventListener("visibilitychange", onVisibilityChange);

  if (prefersReducedMotion) {
    renderFrame(0);
  } else {
    start();
  }

  return () => {
    stop();
    window.removeEventListener("pointermove", onPointerMove);
    window.removeEventListener("resize", onResize);
    document.removeEventListener("visibilitychange", onVisibilityChange);

    disposals.forEach((dispose) => dispose());
    textures.forEach((texture) => texture.dispose());
    scene.traverse((object) => {
      if (object instanceof THREE.Sprite) object.material.dispose();
    });
    scene.clear();
    renderer.dispose();
    renderer.forceContextLoss();
    if (renderer.domElement.parentNode === container) {
      container.removeChild(renderer.domElement);
    }
  };
}

function createRadialTexture(
  THREE: typeof import("three"),
  stops: Array<[number, string]>,
  size = 96,
): import("three").CanvasTexture {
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
    for (const [offset, color] of stops) gradient.addColorStop(offset, color);
    context.fillStyle = gradient;
    context.fillRect(0, 0, size, size);
  }
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

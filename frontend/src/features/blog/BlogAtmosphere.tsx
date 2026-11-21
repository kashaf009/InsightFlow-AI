"use client";

import React, { useEffect, useRef, useState } from "react";

type Cleanup = () => void;
type ThreeModule = typeof import("three");

/**
 * A quiet, bounded Three.js atmosphere for the article studio.
 *
 * It layers slow editorial "ink motes", two thin orbit rings, and one soft
 * glow behind the UI. It shares the workspace navy/aqua palette but is quieter
 * than the analysis ocean: fewer particles, lower DPR, and no heavy geometry.
 * WebGL is optional — the Tailwind gradient/grid backdrop remains if it fails.
 */
export function BlogAtmosphere() {
  const hostRef = useRef<HTMLDivElement | null>(null);
  const [fallback, setFallback] = useState(false);

  useEffect(() => {
    const host = hostRef.current;
    if (!host || typeof window === "undefined") return;

    let disposed = false;
    let cleanup: Cleanup | undefined;

    void import("three")
      .then((THREE) => {
        if (disposed) return;
        cleanup = createScene(THREE, host);
      })
      .catch(() => {
        if (!disposed) setFallback(true);
      });

    return () => {
      disposed = true;
      cleanup?.();
    };
  }, []);

  return (
    <div
      aria-hidden="true"
      className={`pointer-events-none fixed inset-0 z-0 overflow-hidden bg-[radial-gradient(80%_55%_at_50%_0%,rgba(13,42,94,0.58)_0%,transparent_70%),radial-gradient(60%_45%_at_82%_78%,rgba(30,64,175,0.2)_0%,transparent_72%)] ${
        fallback ? "opacity-70" : ""
      }`}
      data-fallback={fallback ? "true" : undefined}
    >
      <div className="absolute inset-0 bg-[linear-gradient(rgba(125,211,252,0.035)_1px,transparent_1px),linear-gradient(90deg,rgba(125,211,252,0.035)_1px,transparent_1px)] [background-size:64px_64px] [mask-image:radial-gradient(90%_70%_at_50%_10%,#000_0%,transparent_78%)]" />
      <div className="absolute inset-0" ref={hostRef} />
    </div>
  );
}

function createScene(THREE: ThreeModule, host: HTMLDivElement): Cleanup {
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  let renderer: import("three").WebGLRenderer;
  try {
    renderer = new THREE.WebGLRenderer({
      alpha: true,
      antialias: false,
      powerPreference: "low-power",
    });
  } catch {
    return () => undefined;
  }

  const disposals: Cleanup[] = [];
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(48, aspect(), 0.1, 60);
  camera.position.set(0, 0, 9);

  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.25));
  renderer.setSize(window.innerWidth, window.innerHeight);
  renderer.setClearColor(0x000000, 0);
  renderer.domElement.className = "block h-full w-full";
  host.appendChild(renderer.domElement);

  const glowTexture = createGlowTexture(THREE);

  /* Drifting ink motes ---------------------------------------------- */
  const moteCount = window.innerWidth < 768 ? 90 : 170;
  const positions = new Float32Array(moteCount * 3);
  const colors = new Float32Array(moteCount * 3);
  const speeds = new Float32Array(moteCount);
  const drift = new Float32Array(moteCount);
  const palette = [
    new THREE.Color(0xbae6fd),
    new THREE.Color(0x7dd3fc),
    new THREE.Color(0x38bdf8),
  ];

  for (let index = 0; index < moteCount; index += 1) {
    positions[index * 3] = (Math.random() - 0.5) * 34;
    positions[index * 3 + 1] = (Math.random() - 0.5) * 24;
    positions[index * 3 + 2] = -14 + Math.random() * 18;

    const color = palette[Math.floor(Math.random() * palette.length)];
    const brightness = 0.4 + Math.random() * 0.5;
    colors[index * 3] = color.r * brightness;
    colors[index * 3 + 1] = color.g * brightness;
    colors[index * 3 + 2] = color.b * brightness;

    speeds[index] = 0.06 + Math.random() * 0.18;
    drift[index] = Math.random() * Math.PI * 2;
  }

  const moteGeometry = new THREE.BufferGeometry();
  moteGeometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  moteGeometry.setAttribute("color", new THREE.BufferAttribute(colors, 3));
  const moteMaterial = new THREE.PointsMaterial({
    map: glowTexture,
    size: 0.12,
    transparent: true,
    opacity: 0.44,
    depthWrite: false,
    vertexColors: true,
    blending: THREE.AdditiveBlending,
    sizeAttenuation: true,
  });
  scene.add(new THREE.Points(moteGeometry, moteMaterial));
  disposals.push(() => {
    moteGeometry.dispose();
    moteMaterial.dispose();
  });

  /* Thin orbit rings ------------------------------------------------- */
  const ringDefinitions = [
    {
      radius: 2.9,
      tube: 0.006,
      color: 0x38bdf8,
      opacity: 0.2,
      speed: 0.05,
      tilt: 1.12,
    },
    {
      radius: 3.8,
      tube: 0.004,
      color: 0x7dd3fc,
      opacity: 0.12,
      speed: -0.035,
      tilt: 1.32,
    },
  ];

  const rings = ringDefinitions.map((definition) => {
    const geometry = new THREE.TorusGeometry(definition.radius, definition.tube, 8, 128);
    const material = new THREE.MeshBasicMaterial({
      color: definition.color,
      transparent: true,
      opacity: definition.opacity,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const mesh = new THREE.Mesh(geometry, material);
    mesh.position.set(0, 0, -4);
    mesh.rotation.set(definition.tilt, 0.28, 0);
    scene.add(mesh);
    disposals.push(() => {
      geometry.dispose();
      material.dispose();
    });
    return { mesh, definition };
  });

  /* One soft glow ---------------------------------------------------- */
  const glowMaterial = new THREE.SpriteMaterial({
    map: glowTexture,
    transparent: true,
    opacity: 0.1,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
  const glow = new THREE.Sprite(glowMaterial);
  glow.position.set(6.2, -3.4, -8);
  glow.scale.setScalar(7);
  scene.add(glow);
  disposals.push(() => glowMaterial.dispose());

  /* Pointer parallax ------------------------------------------------- */
  const pointer = { x: 0, y: 0 };
  const smooth = { x: 0, y: 0 };
  const onPointerMove = (event: PointerEvent) => {
    pointer.x = (event.clientX / Math.max(window.innerWidth, 1)) * 2 - 1;
    pointer.y = (event.clientY / Math.max(window.innerHeight, 1)) * 2 - 1;
  };

  const clock = new THREE.Clock();
  let frame = 0;
  let running = false;

  const renderFrame = (elapsed: number) => {
    const attr = moteGeometry.getAttribute("position") as import("three").BufferAttribute;
    const array = attr.array as Float32Array;
    for (let index = 0; index < moteCount; index += 1) {
      const xIndex = index * 3;
      const yIndex = xIndex + 1;
      array[yIndex] += speeds[index] * 0.012;
      array[xIndex] += Math.sin(elapsed * 0.22 + drift[index]) * 0.0012;
      if (array[yIndex] > 12) array[yIndex] = -12;
    }
    attr.needsUpdate = true;

    rings.forEach(({ mesh, definition }) => {
      mesh.rotation.z = elapsed * definition.speed;
      mesh.rotation.x = definition.tilt + Math.sin(elapsed * 0.12) * 0.04;
    });

    smooth.x += (pointer.x - smooth.x) * 0.035;
    smooth.y += (pointer.y - smooth.y) * 0.035;
    camera.position.x = smooth.x * 0.42;
    camera.position.y = -smooth.y * 0.3;
    camera.lookAt(smooth.x * 0.16, 0, -2);
    scene.rotation.z = Math.sin(elapsed * 0.03) * 0.003;
    glow.scale.setScalar(7 + Math.sin(elapsed * 0.25) * 0.35);

    renderer.render(scene, camera);
  };

  const tick = () => {
    if (!running) return;
    renderFrame(clock.getElapsedTime());
    frame = requestAnimationFrame(tick);
  };

  const start = () => {
    if (running || reducedMotion) return;
    running = true;
    clock.start();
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
    camera.aspect = aspect();
    camera.updateProjectionMatrix();
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.25));
    renderer.setSize(window.innerWidth, window.innerHeight);
    if (reducedMotion) renderFrame(0);
  };

  window.addEventListener("resize", onResize);
  if (!reducedMotion) {
    window.addEventListener("pointermove", onPointerMove, { passive: true });
    document.addEventListener("visibilitychange", onVisibilityChange);
  }

  if (reducedMotion) renderFrame(0);
  else start();

  return () => {
    stop();
    window.removeEventListener("resize", onResize);
    window.removeEventListener("pointermove", onPointerMove);
    document.removeEventListener("visibilitychange", onVisibilityChange);
    disposals.forEach((dispose) => dispose());
    glowTexture.dispose();
    scene.clear();
    renderer.dispose();
    renderer.forceContextLoss();
    if (renderer.domElement.parentNode === host) {
      host.removeChild(renderer.domElement);
    }
  };
}

function aspect(): number {
  return window.innerWidth / Math.max(window.innerHeight, 1);
}

function createGlowTexture(THREE: ThreeModule): import("three").CanvasTexture {
  const canvas = document.createElement("canvas");
  canvas.width = 96;
  canvas.height = 96;
  const context = canvas.getContext("2d");
  if (context) {
    const gradient = context.createRadialGradient(48, 48, 0, 48, 48, 48);
    gradient.addColorStop(0, "rgba(238, 247, 255, 0.95)");
    gradient.addColorStop(0.35, "rgba(125, 211, 252, 0.28)");
    gradient.addColorStop(1, "rgba(56, 189, 248, 0)");
    context.fillStyle = gradient;
    context.fillRect(0, 0, 96, 96);
  }
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

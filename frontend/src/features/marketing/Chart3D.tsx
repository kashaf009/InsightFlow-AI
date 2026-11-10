"use client";

import { useEffect, useRef } from "react";
import * as THREE from "three";

const MONTHS = [
  { label: "Jul", value: 24.8 },
  { label: "Aug", value: 29.4 },
  { label: "Sep", value: 36.1 },
  { label: "Oct", value: 38.1 },
] as const;

function easeOutBack(progress: number): number {
  const c1 = 1.70158;
  const c3 = c1 + 1;
  const t = progress - 1;
  return 1 + c3 * t * t * t + c1 * t * t;
}

function createRadialTexture(color: string): THREE.CanvasTexture {
  const canvas = document.createElement("canvas");
  canvas.width = 128;
  canvas.height = 128;
  const context = canvas.getContext("2d");
  if (context) {
    const gradient = context.createRadialGradient(64, 64, 0, 64, 64, 64);
    gradient.addColorStop(0, color);
    gradient.addColorStop(1, "rgba(56, 189, 248, 0)");
    context.fillStyle = gradient;
    context.fillRect(0, 0, 128, 128);
  }
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

function createLabelSprite(
  text: string,
  options: { color: string; fontSize: number; glow?: string; scale?: [number, number] },
): THREE.Sprite {
  const canvas = document.createElement("canvas");
  canvas.width = 256;
  canvas.height = 64;
  const context = canvas.getContext("2d");
  if (context) {
    context.font = `600 ${options.fontSize}px "Plus Jakarta Sans", Arial, sans-serif`;
    context.textAlign = "center";
    context.textBaseline = "middle";
    if (options.glow) {
      context.shadowColor = options.glow;
      context.shadowBlur = 16;
    }
    context.fillStyle = options.color;
    context.fillText(text, 128, 34);
  }
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  const material = new THREE.SpriteMaterial({
    map: texture,
    transparent: true,
    depthWrite: false,
  });
  const sprite = new THREE.Sprite(material);
  const [scaleX, scaleY] = options.scale ?? [1.5, 0.38];
  sprite.scale.set(scaleX, scaleY, 1);
  return sprite;
}

type BarRig = {
  mesh: THREE.Mesh;
  material: THREE.MeshStandardMaterial;
  labelMaterial: THREE.SpriteMaterial;
};

export function Chart3D() {
  const hostRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const host = hostRef.current;
    if (!host || typeof window === "undefined") return;

    const prefersReducedMotion = window.matchMedia(
      "(prefers-reduced-motion: reduce)",
    ).matches;

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({
        alpha: true,
        antialias: true,
        powerPreference: "high-performance",
      });
    } catch {
      host.dataset.fallback = "true";
      return;
    }

    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.75));
    renderer.setClearColor(0x000000, 0);
    renderer.domElement.className = "home-chart-3d-canvas";
    host.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    scene.fog = new THREE.FogExp2(0x03102a, 0.026);

    const camera = new THREE.PerspectiveCamera(38, 1, 0.1, 60);
    camera.position.set(4.9, 3.9, 7.5);
    camera.lookAt(0, 1.3, 0);

    scene.add(new THREE.AmbientLight(0x2a4d79, 1.5));
    const directional = new THREE.DirectionalLight(0x7dd3fc, 1.7);
    directional.position.set(5, 9, 6);
    scene.add(directional);
    const point = new THREE.PointLight(0x38bdf8, 70, 26, 2);
    point.position.set(-3.6, 4.6, 3.6);
    scene.add(point);

    const pivot = new THREE.Group();
    scene.add(pivot);

    const grid = new THREE.GridHelper(13, 26, 0x1d4e7e, 0x0a2a4d);
    const gridMaterial = grid.material as THREE.LineBasicMaterial;
    gridMaterial.transparent = true;
    gridMaterial.opacity = 0.55;
    pivot.add(grid);

    const glowTexture = createRadialTexture("rgba(56, 189, 248, 0.5)");
    const bars: BarRig[] = [];

    MONTHS.forEach((month, index) => {
      const height = (month.value / 38.1) * 2.9;
      const x = -3.45 + index * 2.3;

      const geometry = new THREE.BoxGeometry(1.15, height, 1.15);
      geometry.translate(0, height / 2, 0);
      const material = new THREE.MeshStandardMaterial({
        color: 0x123a66,
        metalness: 0.35,
        roughness: 0.26,
        emissive: 0x1d4e7e,
        emissiveIntensity: 0.55,
      });
      const mesh = new THREE.Mesh(geometry, material);
      mesh.position.set(x, 0, 0);
      mesh.scale.y = 0.001;
      pivot.add(mesh);

      const edges = new THREE.LineSegments(
        new THREE.EdgesGeometry(geometry),
        new THREE.LineBasicMaterial({
          color: 0x7dd3fc,
          transparent: true,
          opacity: 0.85,
        }),
      );
      mesh.add(edges);

      const glow = new THREE.Mesh(
        new THREE.PlaneGeometry(2.3, 2.3),
        new THREE.MeshBasicMaterial({
          map: glowTexture,
          transparent: true,
          opacity: 0.4,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        }),
      );
      glow.rotation.x = -Math.PI / 2;
      glow.position.set(x, 0.02, 0);
      pivot.add(glow);

      const valueLabel = createLabelSprite(`$${month.value}k`, {
        color: "#eef7ff",
        fontSize: 34,
        glow: "rgba(125, 211, 252, 0.85)",
      });
      valueLabel.material.opacity = 0;
      valueLabel.position.set(x, height + 0.52, 0);
      pivot.add(valueLabel);

      const monthLabel = createLabelSprite(month.label, {
        color: "#93aac8",
        fontSize: 26,
        scale: [0.78, 0.2],
      });
      monthLabel.position.set(x, -0.36, 0);
      pivot.add(monthLabel);

      bars.push({ mesh, material, labelMaterial: valueLabel.material });
    });

    const particleCount = 150;
    const particlePositions = new Float32Array(particleCount * 3);
    const particlePhases = new Float32Array(particleCount);
    for (let index = 0; index < particleCount; index += 1) {
      particlePositions[index * 3] = (Math.random() - 0.5) * 12;
      particlePositions[index * 3 + 1] = Math.random() * 5.2;
      particlePositions[index * 3 + 2] = (Math.random() - 0.5) * 7;
      particlePhases[index] = Math.random() * Math.PI * 2;
    }
    const particleGeometry = new THREE.BufferGeometry();
    particleGeometry.setAttribute(
      "position",
      new THREE.BufferAttribute(particlePositions, 3),
    );
    const particleTexture = createRadialTexture("rgba(186, 230, 253, 0.9)");
    const particleMaterial = new THREE.PointsMaterial({
      size: 0.05,
      map: particleTexture,
      transparent: true,
      opacity: 0.55,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      color: 0xbae6fd,
    });
    pivot.add(new THREE.Points(particleGeometry, particleMaterial));

    const clock = new THREE.Clock();
    let raf = 0;
    let running = false;
    let enterAt = -1;
    let rotationY = 0.35;
    let tiltTarget = 0.05;
    let tiltCurrent = 0.05;
    let lastInteraction = -Infinity;
    let isDragging = false;
    let lastX = 0;
    let lastY = 0;

    const applyRotation = () => {
      pivot.rotation.y = rotationY;
      pivot.rotation.x = tiltCurrent;
    };

    const renderFrame = (elapsed: number) => {
      const sinceEnter = enterAt < 0 ? 0 : Math.max(0, elapsed - enterAt);

      bars.forEach((bar, index) => {
        const progress = Math.min(
          1,
          Math.max(0, (sinceEnter - index * 0.13) / 0.95),
        );
        const eased = progress <= 0 ? 0 : easeOutBack(progress);
        bar.mesh.scale.y = Math.max(0.001, eased);
        bar.labelMaterial.opacity = Math.min(1, progress * 1.6);
        bar.material.emissiveIntensity =
          0.5 + Math.sin(elapsed * 1.5 + index * 1.3) * 0.14;
      });

      const attribute = particleGeometry.getAttribute(
        "position",
      ) as THREE.BufferAttribute;
      const array = attribute.array as Float32Array;
      for (let index = 0; index < particleCount; index += 1) {
        array[index * 3 + 1] += 0.004;
        array[index * 3] +=
          Math.sin(elapsed * 0.4 + particlePhases[index]) * 0.0009;
        if (array[index * 3 + 1] > 5.4) {
          array[index * 3 + 1] = 0;
        }
      }
      attribute.needsUpdate = true;

      if (!isDragging && performance.now() - lastInteraction > 1600) {
        rotationY += 0.0021;
      }
      tiltCurrent += (tiltTarget - tiltCurrent) * 0.08;
      applyRotation();
      renderer.render(scene, camera);
    };

    const renderStatic = () => {
      bars.forEach((bar) => {
        bar.mesh.scale.y = 1;
        bar.labelMaterial.opacity = 1;
      });
      applyRotation();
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
      if (enterAt < 0) {
        enterAt = clock.getElapsedTime();
      }
      raf = requestAnimationFrame(tick);
    };

    const stop = () => {
      running = false;
      cancelAnimationFrame(raf);
    };

    const onPointerDown = (event: PointerEvent) => {
      isDragging = true;
      lastX = event.clientX;
      lastY = event.clientY;
      lastInteraction = performance.now();
      host.classList.add("is-grabbing");
    };

    const onPointerMove = (event: PointerEvent) => {
      if (!isDragging) return;
      rotationY += (event.clientX - lastX) * 0.006;
      tiltTarget = Math.min(
        0.24,
        Math.max(-0.1, tiltTarget + (event.clientY - lastY) * 0.0025),
      );
      lastX = event.clientX;
      lastY = event.clientY;
      lastInteraction = performance.now();
      if (prefersReducedMotion) {
        tiltCurrent = tiltTarget;
        renderStatic();
      }
    };

    const onPointerUp = () => {
      isDragging = false;
      lastInteraction = performance.now();
      host.classList.remove("is-grabbing");
    };

    const onVisibilityChange = () => {
      if (document.hidden) {
        stop();
      } else {
        start();
      }
    };

    const resize = () => {
      const width = Math.max(host.clientWidth, 1);
      const height = Math.max(host.clientHeight, 1);
      renderer.setSize(width, height, false);
      camera.aspect = width / height;
      camera.updateProjectionMatrix();
      if (prefersReducedMotion) {
        renderStatic();
      }
    };

    const observer = new IntersectionObserver(
      (entries) => {
        const isVisible = entries[0]?.isIntersecting ?? false;
        if (isVisible) {
          start();
        } else {
          stop();
        }
      },
      { threshold: 0.3 },
    );
    observer.observe(host);

    const resizeObserver = new ResizeObserver(resize);
    resizeObserver.observe(host);

    host.addEventListener("pointerdown", onPointerDown);
    window.addEventListener("pointermove", onPointerMove, { passive: true });
    window.addEventListener("pointerup", onPointerUp, { passive: true });
    window.addEventListener("pointercancel", onPointerUp, { passive: true });
    document.addEventListener("visibilitychange", onVisibilityChange);

    resize();

    if (prefersReducedMotion) {
      renderStatic();
    } else {
      start();
    }

    return () => {
      stop();
      observer.disconnect();
      resizeObserver.disconnect();
      host.removeEventListener("pointerdown", onPointerDown);
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("pointerup", onPointerUp);
      window.removeEventListener("pointercancel", onPointerUp);
      document.removeEventListener("visibilitychange", onVisibilityChange);

      scene.traverse((object) => {
        if (object instanceof THREE.Sprite) {
          object.material.map?.dispose();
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
            | THREE.Material
            | THREE.Material[];
          if (Array.isArray(material)) {
            material.forEach((entry) => entry.dispose());
          } else {
            const withMap = material as THREE.Material & {
              map?: THREE.Texture | null;
            };
            withMap.map?.dispose();
            material.dispose();
          }
        }
      });

      glowTexture.dispose();
      particleTexture.dispose();
      renderer.dispose();
      renderer.forceContextLoss();
      if (renderer.domElement.parentNode === host) {
        host.removeChild(renderer.domElement);
      }
    };
  }, []);

  return (
    <div aria-hidden="true" className="home-chart-3d-host" ref={hostRef} />
  );
}

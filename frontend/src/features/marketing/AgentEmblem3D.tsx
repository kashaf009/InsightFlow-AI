"use client";

import { useEffect, useRef } from "react";
import * as THREE from "three";

type EmblemVariant = "analysis" | "blog";

function createGlowTexture(color: string): THREE.CanvasTexture {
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

type OrbitRig = {
  spinner: THREE.Object3D;
  speed: number;
};

type CubeRig = {
  mesh: THREE.Mesh;
  material: THREE.MeshBasicMaterial;
  offset: number;
};

export function AgentEmblem3D({ variant }: { variant: EmblemVariant }) {
  const hostRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const host = hostRef.current;
    if (!host || typeof window === "undefined") return;

    const prefersReducedMotion = window.matchMedia(
      "(prefers-reduced-motion: reduce)",
    ).matches;

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true });
    } catch {
      host.dataset.fallback = "true";
      return;
    }

    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.75));
    renderer.setClearColor(0x000000, 0);
    renderer.domElement.className = "home-emblem-canvas";
    host.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(42, 1, 0.1, 30);
    camera.position.set(0, 0.1, 3.2);
    camera.lookAt(0, 0, 0);

    scene.add(new THREE.AmbientLight(0x2a4d79, 1.6));
    const key = new THREE.DirectionalLight(0x7dd3fc, 2.0);
    key.position.set(3, 5, 4);
    scene.add(key);

    const group = new THREE.Group();
    scene.add(group);

    const glowTexture = createGlowTexture("rgba(56, 189, 248, 0.4)");
    const glowSprite = new THREE.Sprite(
      new THREE.SpriteMaterial({
        map: glowTexture,
        transparent: true,
        opacity: 0.32,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      }),
    );
    glowSprite.scale.setScalar(2.1);
    glowSprite.position.set(0, -0.05, -0.4);
    group.add(glowSprite);

    const orbitRigs: OrbitRig[] = [];
    const cubeRigs: CubeRig[] = [];
    let leftPage: THREE.Mesh | null = null;
    let rightPage: THREE.Mesh | null = null;
    let animate: (elapsed: number, smoothX: number, smoothY: number) => void;

    if (variant === "analysis") {
      const knotGeometry = new THREE.TorusKnotGeometry(0.52, 0.17, 110, 16);
      const knot = new THREE.Mesh(
        knotGeometry,
        new THREE.MeshStandardMaterial({
          color: 0x10315c,
          metalness: 0.55,
          roughness: 0.28,
          emissive: 0x1d4e7e,
          emissiveIntensity: 0.6,
        }),
      );
      group.add(knot);

      const wire = new THREE.Mesh(
        knotGeometry,
        new THREE.MeshBasicMaterial({
          color: 0x7dd3fc,
          wireframe: true,
          transparent: true,
          opacity: 0.3,
        }),
      );
      wire.scale.setScalar(1.08);
      group.add(wire);

      const ringGeometry = new THREE.TorusGeometry(0.95, 0.008, 8, 80);
      const ringMaterial = new THREE.MeshBasicMaterial({
        color: 0x38bdf8,
        transparent: true,
        opacity: 0.35,
      });
      const ringOne = new THREE.Mesh(ringGeometry, ringMaterial);
      ringOne.rotation.x = 1.25;
      group.add(ringOne);
      const ringTwo = new THREE.Mesh(ringGeometry, ringMaterial);
      ringTwo.rotation.set(0.5, 0, 0.85);
      group.add(ringTwo);

      const makeOrbit = (
        rotation: [number, number, number],
        color: number,
        speed: number,
      ) => {
        const tilt = new THREE.Object3D();
        tilt.rotation.set(rotation[0], rotation[1], rotation[2]);
        const spinner = new THREE.Object3D();
        const node = new THREE.Mesh(
          new THREE.SphereGeometry(0.05, 12, 12),
          new THREE.MeshBasicMaterial({ color }),
        );
        node.position.x = 0.95;
        spinner.add(node);
        tilt.add(spinner);
        group.add(tilt);
        orbitRigs.push({ spinner, speed });
      };

      makeOrbit([1.25, 0, 0], 0xbae6fd, 0.9);
      makeOrbit([0.5, 0, 0.85], 0x7dd3fc, -0.65);

      animate = (elapsed, smoothX, smoothY) => {
        group.rotation.y = elapsed * 0.3 + smoothX * 0.55;
        group.rotation.x = Math.sin(elapsed * 0.4) * 0.1 + smoothY * 0.28;
        orbitRigs.forEach((rig) => {
          rig.spinner.rotation.z = elapsed * rig.speed;
        });
        glowSprite.material.opacity =
          0.28 + Math.sin(elapsed * 1.3) * 0.1;
      };
    } else {
      const pageGeometry = new THREE.BoxGeometry(0.62, 0.05, 0.88);
      const pageMaterial = new THREE.MeshStandardMaterial({
        color: 0x14335f,
        metalness: 0.3,
        roughness: 0.35,
        emissive: 0x1d4e7e,
        emissiveIntensity: 0.5,
      });
      const edgeMaterial = new THREE.LineBasicMaterial({
        color: 0x7dd3fc,
        transparent: true,
        opacity: 0.7,
      });

      leftPage = new THREE.Mesh(pageGeometry, pageMaterial);
      leftPage.position.set(-0.27, 0, 0);
      leftPage.rotation.z = -0.34;
      leftPage.add(new THREE.LineSegments(new THREE.EdgesGeometry(pageGeometry), edgeMaterial));
      group.add(leftPage);

      rightPage = new THREE.Mesh(pageGeometry, pageMaterial);
      rightPage.position.set(0.27, 0, 0);
      rightPage.rotation.z = 0.34;
      rightPage.add(new THREE.LineSegments(new THREE.EdgesGeometry(pageGeometry), edgeMaterial));
      group.add(rightPage);

      const spine = new THREE.Mesh(
        new THREE.BoxGeometry(0.06, 0.09, 0.92),
        pageMaterial,
      );
      spine.position.set(0, -0.02, 0);
      group.add(spine);

      for (let index = 0; index < 3; index += 1) {
        const cubeMaterial = new THREE.MeshBasicMaterial({
          color: 0x9fdcff,
          transparent: true,
        });
        const cube = new THREE.Mesh(
          new THREE.BoxGeometry(0.09, 0.09, 0.09),
          cubeMaterial,
        );
        cube.position.set(-0.12 + index * 0.14, 0.3, 0.05 - index * 0.1);
        group.add(cube);
        cubeRigs.push({ mesh: cube, material: cubeMaterial, offset: index * 0.34 });
      }

      animate = (elapsed, smoothX, smoothY) => {
        group.rotation.y =
          0.25 + Math.sin(elapsed * 0.35) * 0.4 + smoothX * 0.3;
        group.rotation.x = Math.sin(elapsed * 0.5) * 0.06 + smoothY * 0.18;
        group.position.y = Math.sin(elapsed * 0.9) * 0.05;
        if (leftPage) {
          leftPage.rotation.z = -0.34 + Math.sin(elapsed * 0.7) * 0.05;
        }
        if (rightPage) {
          rightPage.rotation.z = 0.34 - Math.sin(elapsed * 0.7) * 0.05;
        }
        cubeRigs.forEach((rig) => {
          const progress = (elapsed * 0.22 + rig.offset) % 1;
          rig.mesh.position.y = 0.28 + progress * 0.85;
          rig.material.opacity = 1 - progress;
          rig.mesh.rotation.y = elapsed * 0.8 + rig.offset;
        });
        glowSprite.material.opacity =
          0.26 + Math.sin(elapsed * 1.1) * 0.08;
      };
    }

    const clock = new THREE.Clock();
    let raf = 0;
    let running = false;
    const pointer = { x: 0, y: 0 };
    const smooth = { x: 0, y: 0 };

    const onPointerMove = (event: PointerEvent) => {
      pointer.x = (event.clientX / window.innerWidth) * 2 - 1;
      pointer.y = (event.clientY / window.innerHeight) * 2 - 1;
    };

    const renderFrame = (elapsed: number) => {
      smooth.x += (pointer.x - smooth.x) * 0.06;
      smooth.y += (pointer.y - smooth.y) * 0.06;
      animate(elapsed, smooth.x, smooth.y);
      renderer.render(scene, camera);
    };

    const renderStatic = () => {
      animate(0.6, 0, 0);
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

    window.addEventListener("pointermove", onPointerMove, { passive: true });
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
      window.removeEventListener("pointermove", onPointerMove);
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
      renderer.dispose();
      renderer.forceContextLoss();
      if (renderer.domElement.parentNode === host) {
        host.removeChild(renderer.domElement);
      }
    };
  }, [variant]);

  return <span aria-hidden="true" className="home-emblem" ref={hostRef} />;
}

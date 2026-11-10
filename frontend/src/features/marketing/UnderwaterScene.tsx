"use client";

import { useEffect, useRef } from "react";
import * as THREE from "three";

type Cleanup = () => void;

function createRadialTexture(
  stops: Array<[number, string]>,
  size = 128,
): THREE.CanvasTexture {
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
    for (const [offset, color] of stops) {
      gradient.addColorStop(offset, color);
    }
    context.fillStyle = gradient;
    context.fillRect(0, 0, size, size);
  }

  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

function createBubbleTexture(): THREE.CanvasTexture {
  const size = 128;
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const context = canvas.getContext("2d");

  if (context) {
    const gradient = context.createRadialGradient(46, 44, 6, 64, 64, 58);
    gradient.addColorStop(0, "rgba(225, 242, 255, 0.85)");
    gradient.addColorStop(0.35, "rgba(125, 211, 252, 0.16)");
    gradient.addColorStop(0.8, "rgba(56, 189, 248, 0.05)");
    gradient.addColorStop(1, "rgba(56, 189, 248, 0)");
    context.fillStyle = gradient;
    context.fillRect(0, 0, size, size);

    context.strokeStyle = "rgba(186, 230, 253, 0.85)";
    context.lineWidth = 2.5;
    context.beginPath();
    context.arc(64, 64, 45, 0, Math.PI * 2);
    context.stroke();

    context.fillStyle = "rgba(240, 255, 255, 0.9)";
    context.beginPath();
    context.arc(47, 44, 4, 0, Math.PI * 2);
    context.fill();
  }

  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

export function UnderwaterScene() {
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const container = containerRef.current;
    if (!container || typeof window === "undefined") return;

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
      container.dataset.fallback = "true";
      return;
    }

    const disposals: Cleanup[] = [];
    const textures: THREE.Texture[] = [];
    const scene = new THREE.Scene();
    scene.fog = new THREE.FogExp2(0x03102a, 0.038);

    const camera = new THREE.PerspectiveCamera(
      52,
      window.innerWidth / window.innerHeight,
      0.1,
      80,
    );
    camera.position.set(0, 0.6, 9);
    camera.lookAt(0, 0, 0);

    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.5));
    renderer.setSize(window.innerWidth, window.innerHeight);
    renderer.setClearColor(0x000000, 0);
    renderer.domElement.className = "home-scene-canvas";
    container.appendChild(renderer.domElement);

    const isCompact = window.innerWidth < 768;

    /* ---------------------------------------------------------------- */
    /* Caustic floor                                                     */
    /* ---------------------------------------------------------------- */
    const causticMaterial = new THREE.ShaderMaterial({
      uniforms: { uTime: { value: 0 } },
      vertexShader: `
        varying vec2 vUv;
        void main() {
          vUv = uv;
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }
      `,
      fragmentShader: `
        varying vec2 vUv;
        uniform float uTime;

        float caustic(vec2 p, float t) {
          float v = 0.0;
          v += sin(p.x * 3.1 + t * 1.35 + sin(p.y * 2.4 + t * 0.9));
          v += sin(p.y * 2.7 - t * 1.05 + sin(p.x * 1.9 - t * 0.7));
          v += sin((p.x + p.y) * 1.8 + t * 0.85);
          v += sin(length(p * 0.7) * 5.0 - t * 1.2);
          return v * 0.25 + 0.5;
        }

        void main() {
          vec2 p = vUv * vec2(3.4, 1.9);
          float t = uTime * 0.22;
          float c = caustic(p, t);
          float glow = pow(smoothstep(0.52, 1.0, c), 2.2);

          vec3 deep = vec3(0.005, 0.022, 0.052);
          vec3 light = vec3(0.22, 0.55, 0.92);
          vec3 color = mix(deep, light, glow * 0.8);

          float topFade = smoothstep(0.0, 0.75, vUv.y);
          float alpha = (0.34 + glow * 0.5) * (0.35 + topFade * 0.65);
          gl_FragColor = vec4(color, alpha);
        }
      `,
      transparent: true,
      depthWrite: false,
    });

    const causticGeometry = new THREE.PlaneGeometry(64, 42);
    const causticPlane = new THREE.Mesh(causticGeometry, causticMaterial);
    causticPlane.position.set(0, 0, -20);
    scene.add(causticPlane);

    disposals.push(() => {
      causticGeometry.dispose();
      causticMaterial.dispose();
    });

    /* ---------------------------------------------------------------- */
    /* Volumetric light shafts                                           */
    /* ---------------------------------------------------------------- */
    const shaftGeometry = new THREE.PlaneGeometry(4.4, 34);
    const shaftMaterials: THREE.ShaderMaterial[] = [];
    const shaftConfigs = [
      { x: -7.4, z: -7, rotation: 0.22, opacity: 0.55 },
      { x: -1.8, z: -9, rotation: -0.12, opacity: 0.4 },
      { x: 4.6, z: -6, rotation: -0.28, opacity: 0.5 },
      { x: 9.4, z: -10, rotation: 0.16, opacity: 0.3 },
    ];

    for (const config of shaftConfigs) {
      const material = new THREE.ShaderMaterial({
        uniforms: {
          uTime: { value: Math.random() * 6 },
          uStrength: { value: config.opacity },
        },
        vertexShader: `
          varying vec2 vUv;
          void main() {
            vUv = uv;
            gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
          }
        `,
        fragmentShader: `
          varying vec2 vUv;
          uniform float uTime;
          uniform float uStrength;

          void main() {
            float edge =
              smoothstep(0.0, 0.28, vUv.x) *
              smoothstep(1.0, 0.72, vUv.x);
            float downward = smoothstep(0.0, 0.82, vUv.y);
            float shimmer = 0.55 + 0.45 * sin(vUv.y * 9.0 + uTime * 0.7);
            float alpha = edge * downward * shimmer * 0.11 * uStrength;
            gl_FragColor = vec4(vec3(0.55, 0.78, 1.0), alpha);
          }
        `,
        transparent: true,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      });

      const shaft = new THREE.Mesh(shaftGeometry, material);
      shaft.position.set(config.x, 4.5, config.z);
      shaft.rotation.z = config.rotation;
      scene.add(shaft);
      shaftMaterials.push(material);
    }

    disposals.push(() => {
      shaftGeometry.dispose();
      shaftMaterials.forEach((material) => material.dispose());
    });

    /* ---------------------------------------------------------------- */
    /* Marine snow                                                       */
    /* ---------------------------------------------------------------- */
    const snowCount = isCompact ? 520 : 1180;
    const snowPositions = new Float32Array(snowCount * 3);
    const snowColors = new Float32Array(snowCount * 3);
    const snowSpeeds = new Float32Array(snowCount);
    const snowDrift = new Float32Array(snowCount);
    const snowPalette = [
      new THREE.Color(0xe0f2fe),
      new THREE.Color(0xf0f9ff),
      new THREE.Color(0x7dd3fc),
      new THREE.Color(0x60a5fa),
    ];

    for (let index = 0; index < snowCount; index += 1) {
      snowPositions[index * 3] = (Math.random() - 0.5) * 50;
      snowPositions[index * 3 + 1] = (Math.random() - 0.5) * 34;
      snowPositions[index * 3 + 2] = -22 + Math.random() * 28;

      const color = snowPalette[Math.floor(Math.random() * snowPalette.length)];
      const brightness = 0.45 + Math.random() * 0.55;
      snowColors[index * 3] = color.r * brightness;
      snowColors[index * 3 + 1] = color.g * brightness;
      snowColors[index * 3 + 2] = color.b * brightness;

      snowSpeeds[index] = 0.12 + Math.random() * 0.5;
      snowDrift[index] = Math.random() * Math.PI * 2;
    }

    const snowGeometry = new THREE.BufferGeometry();
    snowGeometry.setAttribute(
      "position",
      new THREE.BufferAttribute(snowPositions, 3),
    );
    snowGeometry.setAttribute("color", new THREE.BufferAttribute(snowColors, 3));

    const snowTexture = createRadialTexture([
      [0, "rgba(255, 255, 255, 1)"],
      [0.35, "rgba(190, 250, 255, 0.7)"],
      [1, "rgba(103, 232, 249, 0)"],
    ]);
    textures.push(snowTexture);

    const snowMaterial = new THREE.PointsMaterial({
      size: isCompact ? 0.1 : 0.085,
      map: snowTexture,
      transparent: true,
      opacity: 0.72,
      depthWrite: false,
      vertexColors: true,
      blending: THREE.AdditiveBlending,
      sizeAttenuation: true,
    });
    const snow = new THREE.Points(snowGeometry, snowMaterial);
    scene.add(snow);

    disposals.push(() => {
      snowGeometry.dispose();
      snowMaterial.dispose();
    });

    /* ---------------------------------------------------------------- */
    /* Bubbles                                                           */
    /* ---------------------------------------------------------------- */
    const bubbleTexture = createBubbleTexture();
    textures.push(bubbleTexture);
    const bubbleMaterial = new THREE.SpriteMaterial({
      map: bubbleTexture,
      transparent: true,
      opacity: 0.55,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });

    const bubbleCount = isCompact ? 18 : 34;
    const bubbles: THREE.Sprite[] = [];
    const bubbleData: Array<{
      speed: number;
      phase: number;
      sway: number;
      resetY: number;
    }> = [];

    for (let index = 0; index < bubbleCount; index += 1) {
      const sprite = new THREE.Sprite(bubbleMaterial.clone());
      const scale = 0.16 + Math.random() * 0.5;
      sprite.scale.setScalar(scale);
      sprite.position.set(
        (Math.random() - 0.5) * 24,
        (Math.random() - 0.5) * 22,
        -14 + Math.random() * 15,
      );
      sprite.material.opacity = 0.28 + Math.random() * 0.4;
      scene.add(sprite);
      bubbles.push(sprite);
      bubbleData.push({
        speed: 0.25 + Math.random() * 0.65,
        phase: Math.random() * Math.PI * 2,
        sway: 0.3 + Math.random() * 1.1,
        resetY: -11 - Math.random() * 4,
      });
    }

    disposals.push(() => {
      bubbles.forEach((bubble) => {
        bubble.material.dispose();
      });
      bubbleMaterial.dispose();
    });

    /* ---------------------------------------------------------------- */
    /* Data currents                                                     */
    /* ---------------------------------------------------------------- */
    const currentCount = 150;
    const currents: Array<{
      geometry: THREE.BufferGeometry;
      material: THREE.LineBasicMaterial;
      line: THREE.Line;
      baseY: number;
      depth: number;
      phase: number;
      speed: number;
    }> = [];

    for (let layer = 0; layer < 3; layer += 1) {
      const positions = new Float32Array(currentCount * 3);
      const geometry = new THREE.BufferGeometry();
      geometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));

      const material = new THREE.LineBasicMaterial({
        color: layer === 1 ? 0x7dd3fc : 0x38bdf8,
        transparent: true,
        opacity: layer === 1 ? 0.24 : 0.16,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      });

      const line = new THREE.Line(geometry, material);
      scene.add(line);

      const current = {
        geometry,
        material,
        line,
        baseY: -2.6 + layer * 2.1,
        depth: -11 + layer * 2.2,
        phase: layer * 2.2,
        speed: 0.35 + layer * 0.14,
      };
      currents.push(current);

      disposals.push(() => {
        geometry.dispose();
        material.dispose();
      });
    }

    /* ---------------------------------------------------------------- */
    /* Bioluminescent orbs                                               */
    /* ---------------------------------------------------------------- */
    const orbDefinitions = [
      {
        color: "rgba(125, 211, 252, 0.5)",
        position: new THREE.Vector3(8.4, 2.2, -8),
        scale: 7.5,
      },
      {
        color: "rgba(56, 189, 248, 0.34)",
        position: new THREE.Vector3(-9.4, -3.4, -12),
        scale: 9,
      },
      {
        color: "rgba(186, 230, 253, 0.3)",
        position: new THREE.Vector3(2.4, -5.8, -16),
        scale: 11,
      },
    ];

    const orbs: THREE.Sprite[] = [];
    for (const definition of orbDefinitions) {
      const texture = createRadialTexture([
        [0, definition.color],
        [0.4, definition.color.replace(/[\d.]+\)$/, "0.14)")],
        [1, definition.color.replace(/[\d.]+\)$/, "0)")],
      ]);
      textures.push(texture);

      const material = new THREE.SpriteMaterial({
        map: texture,
        transparent: true,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      });
      const sprite = new THREE.Sprite(material);
      sprite.position.copy(definition.position);
      sprite.scale.setScalar(definition.scale);
      scene.add(sprite);
      orbs.push(sprite);

      disposals.push(() => material.dispose());
    }

    /* ---------------------------------------------------------------- */
    /* Interaction + loop                                                */
    /* ---------------------------------------------------------------- */
    const pointer = { x: 0, y: 0 };
    const smoothed = { x: 0, y: 0 };
    let scrollProgress = 0;
    let scrollTarget = 0;
    let animationFrame = 0;
    let running = false;
    const clock = new THREE.Clock();

    const onPointerMove = (event: PointerEvent) => {
      pointer.x = (event.clientX / window.innerWidth) * 2 - 1;
      pointer.y = (event.clientY / window.innerHeight) * 2 - 1;
    };

    const onScroll = () => {
      const scrollable =
        document.documentElement.scrollHeight - window.innerHeight;
      scrollTarget = scrollable > 0 ? window.scrollY / scrollable : 0;
    };

    const renderFrame = (time: number) => {
      /* caustics + shafts */
      causticMaterial.uniforms.uTime.value = time;
      shaftMaterials.forEach((material, index) => {
        material.uniforms.uTime.value = time + index * 1.7;
      });

      /* marine snow */
      const snowAttr = snowGeometry.getAttribute(
        "position",
      ) as THREE.BufferAttribute;
      const snowArray = snowAttr.array as Float32Array;
      for (let index = 0; index < snowCount; index += 1) {
        const yIndex = index * 3 + 1;
        snowArray[yIndex] += snowSpeeds[index] * 0.016;
        snowArray[index * 3] +=
          Math.sin(time * 0.35 + snowDrift[index]) * 0.0016;
        if (snowArray[yIndex] > 17) {
          snowArray[yIndex] = -17;
        }
      }
      snowAttr.needsUpdate = true;

      /* bubbles */
      bubbles.forEach((bubble, index) => {
        const data = bubbleData[index];
        bubble.position.y += data.speed * 0.016;
        bubble.position.x +=
          Math.sin(time * 0.6 + data.phase) * data.sway * 0.0025;
        if (bubble.position.y > 12) {
          bubble.position.y = data.resetY;
          bubble.position.x = (Math.random() - 0.5) * 24;
        }
      });

      /* currents */
      currents.forEach((current) => {
        const attr = current.geometry.getAttribute(
          "position",
        ) as THREE.BufferAttribute;
        const array = attr.array as Float32Array;
        for (let index = 0; index < currentCount; index += 1) {
          const ratio = index / (currentCount - 1);
          const x = -20 + ratio * 40;
          array[index * 3] = x;
          array[index * 3 + 1] =
            current.baseY +
            Math.sin(x * 0.32 + time * current.speed + current.phase) * 0.55 +
            Math.sin(x * 0.12 - time * 0.4) * 0.85;
          array[index * 3 + 2] =
            current.depth + Math.sin(x * 0.2 + time * 0.3) * 0.5;
        }
        attr.needsUpdate = true;
      });

      /* orbs */
      orbs.forEach((orb, index) => {
        const definition = orbDefinitions[index];
        const pulse = 1 + Math.sin(time * 0.5 + index * 1.8) * 0.06;
        orb.scale.setScalar(definition.scale * pulse);
        orb.position.y =
          definition.position.y + Math.sin(time * 0.28 + index) * 0.35;
      });

      /* pointer + scroll dive */
      smoothed.x += (pointer.x - smoothed.x) * 0.045;
      smoothed.y += (pointer.y - smoothed.y) * 0.045;
      scrollProgress += (scrollTarget - scrollProgress) * 0.06;

      camera.position.x = smoothed.x * 0.9;
      camera.position.y = 0.6 - smoothed.y * 0.7 - scrollProgress * 3.4;
      camera.position.z = 9 - scrollProgress * 1.1;
      camera.lookAt(smoothed.x * 0.35, camera.position.y * 0.4, -2);
      scene.rotation.z = Math.sin(time * 0.05) * 0.006 + smoothed.x * 0.004;

      renderer.render(scene, camera);
    };

    const tick = () => {
      if (!running) return;
      renderFrame(clock.getElapsedTime());
      animationFrame = requestAnimationFrame(tick);
    };

    const start = () => {
      if (running || prefersReducedMotion) return;
      running = true;
      animationFrame = requestAnimationFrame(tick);
    };

    const stop = () => {
      running = false;
      cancelAnimationFrame(animationFrame);
    };

    const onVisibilityChange = () => {
      if (document.hidden) {
        stop();
      } else {
        start();
      }
    };

    const onResize = () => {
      camera.aspect = window.innerWidth / window.innerHeight;
      camera.updateProjectionMatrix();
      renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.5));
      renderer.setSize(window.innerWidth, window.innerHeight);
      if (prefersReducedMotion) {
        renderFrame(0);
      }
    };

    window.addEventListener("pointermove", onPointerMove, { passive: true });
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onResize);
    document.addEventListener("visibilitychange", onVisibilityChange);

    onScroll();

    if (prefersReducedMotion) {
      renderFrame(0);
    } else {
      start();
    }

    return () => {
      stop();
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onResize);
      document.removeEventListener("visibilitychange", onVisibilityChange);

      disposals.forEach((dispose) => dispose());
      textures.forEach((texture) => texture.dispose());
      scene.traverse((object) => {
        if (object instanceof THREE.Sprite) {
          object.material.dispose();
        }
      });
      scene.clear();
      renderer.dispose();
      renderer.forceContextLoss();
      if (renderer.domElement.parentNode === container) {
        container.removeChild(renderer.domElement);
      }
    };
  }, []);

  return <div aria-hidden="true" className="home-scene" ref={containerRef} />;
}

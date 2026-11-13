/** Save the rendered SVG inside a chart card as a high-resolution PNG.
 *
 * Charts are plain SVG (Recharts and the hand-built waterfall/box plots), so
 * the browser can rasterise them without any extra dependency. The export is
 * deliberately local: no upload, no server render, no hidden state.
 */
export async function exportChartPng(
  host: HTMLElement,
  title: string,
  fileName: string,
): Promise<void> {
  const svg = host.querySelector("svg");
  if (!svg) throw new Error("The chart is not ready to export.");

  const bounds = svg.getBoundingClientRect();
  const width = Math.max(Math.round(bounds.width), 360);
  const height = Math.max(Math.round(bounds.height), 220);
  const scale = 2;
  const titleBand = 54;

  const clone = svg.cloneNode(true) as SVGSVGElement;
  clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  clone.setAttribute("width", String(width));
  clone.setAttribute("height", String(height));
  clone.style.fontFamily = 'system-ui, -apple-system, "Segoe UI", sans-serif';
  clone.style.background = "#071733";

  const serialized = new XMLSerializer().serializeToString(clone);
  const source = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(serialized)}`;

  const image = await loadImage(source);
  const canvas = document.createElement("canvas");
  canvas.width = width * scale;
  canvas.height = (height + titleBand) * scale;
  const context = canvas.getContext("2d");
  if (!context) throw new Error("The browser could not create a canvas.");

  context.scale(scale, scale);
  context.fillStyle = "#071733";
  context.fillRect(0, 0, width, height + titleBand);

  context.fillStyle = "#eef7ff";
  context.font = '600 16px system-ui, -apple-system, "Segoe UI", sans-serif';
  context.textBaseline = "middle";
  context.fillText(truncate(title, 72), 20, 28);

  context.fillStyle = "#7f9ab9";
  context.font = '11px system-ui, -apple-system, "Segoe UI", sans-serif';
  context.fillText("InsightFlow AI · stored analysis result", 20, 45);

  context.drawImage(image, 0, titleBand, width, height);

  const blob = await toBlob(canvas);
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${slug(fileName)}.png`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

function loadImage(source: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const image = new Image();
    image.onload = () => resolve(image);
    image.onerror = () => reject(new Error("The chart could not be rasterised."));
    image.src = source;
  });
}

function toBlob(canvas: HTMLCanvasElement): Promise<Blob> {
  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (blob) resolve(blob);
      else reject(new Error("The chart image could not be created."));
    }, "image/png");
  });
}

function truncate(value: string, limit: number): string {
  return value.length <= limit ? value : `${value.slice(0, limit - 1)}…`;
}

function slug(value: string): string {
  return (
    value
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "") || "chart"
  );
}

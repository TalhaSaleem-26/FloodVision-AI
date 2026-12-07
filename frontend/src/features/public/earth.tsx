import { useEffect, useRef, useState } from "react";

const vertex = `attribute vec2 position; varying vec2 uv;
void main() { uv = position; gl_Position = vec4(position, 0., 1.); }`;
const fragment = `precision mediump float;
varying vec2 uv;
uniform float spin;
uniform sampler2D surface;
void main() {
  vec2 q = (uv - vec2(0., .11)) / .72;
  float radius = length(q);
  if (radius > 1.) {
    gl_FragColor = vec4(.28,.61,.95,.46*exp(-44.*(radius-1.)));
    return;
  }
  float depth = sqrt(max(0.,1.-dot(q,q)));
  vec3 n = vec3(q,depth);
  float tilt = .27;
  vec3 globe = vec3(n.x,n.y*cos(tilt)+n.z*sin(tilt),n.z*cos(tilt)-n.y*sin(tilt));
  vec2 map = vec2(fract(.5+(atan(globe.x,globe.z)+spin)/6.2831853), .5-asin(clamp(globe.y,-1.,1.))/3.1415927);
  vec3 terrain = texture2D(surface,map).rgb;
  vec3 sun = normalize(vec3(-.55,.58,.73));
  float daylight = dot(n,sun);
  float cloud = pow(max(0.,sin(map.x*183.+sin(map.y*29.)*5.)*cos(map.y*94.+map.x*30.)),10.)*.11;
  terrain = mix(terrain,vec3(.76,.83,.89),cloud);
  vec3 color = terrain*(.08+.92*smoothstep(-.15,.72,daylight));
  color += pow(1.-depth,3.)*vec3(.10,.27,.42)*(.35+.65*max(0.,daylight));
  gl_FragColor = vec4(color,smoothstep(.99,1.,radius)*(-1.)+1.);
}`;
function renderer(canvas: HTMLCanvasElement, image: HTMLImageElement) {
  const gl = canvas.getContext("webgl", { alpha: true, antialias: false, premultipliedAlpha: false });
  if (!gl) return;
  const program = gl.createProgram();
  const buffer = gl.createBuffer();
  const texture = gl.createTexture();
  const shaders: WebGLShader[] = [];
  function dispose() {
    shaders.forEach((shader) => gl?.deleteShader(shader));
    gl?.deleteTexture(texture);
    gl?.deleteBuffer(buffer);
    gl?.deleteProgram(program);
  }
  try {
    if (!program || !buffer || !texture) return;
    for (const [type, source] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]] as const) {
      const shader = gl.createShader(type);
      if (!shader) return;
      shaders.push(shader);
      gl.shaderSource(shader, source);
      gl.compileShader(shader);
      if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) return;
      gl.attachShader(program, shader);
    }
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return;
    gl.useProgram(program);
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
    const position = gl.getAttribLocation(program, "position");
    gl.enableVertexAttribArray(position);
    gl.vertexAttribPointer(position, 2, gl.FLOAT, false, 0, 0);
    gl.bindTexture(gl.TEXTURE_2D, texture);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, image);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    const spin = gl.getUniformLocation(program, "spin");
    return {
      dispose,
      draw(angle: number) {
        const side = Math.max(1, Math.min(720, Math.round(canvas.clientWidth * Math.min(devicePixelRatio || 1, 1.5))));
        if (canvas.width !== side || canvas.height !== side) canvas.width = canvas.height = side;
        gl.viewport(0, 0, side, side);
        gl.uniform1f(spin, angle);
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      },
    };
  } finally {
    if (!program || !gl.getProgramParameter(program, gl.LINK_STATUS)) dispose();
  }
}

export default function Earth({ unavailable }: { unavailable: () => void }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [angle, setAngle] = useState(22);
  const [texture, setTexture] = useState<HTMLImageElement>();
  const [zoom, setZoom] = useState(1);
  const redraw = useRef<(() => void) | undefined>(undefined);
  const current = useRef(angle);
  useEffect(() => {
    const image = new Image();
    let active = true;
    image.src = matchMedia("(max-width: 640px), (prefers-reduced-data: reduce)").matches
      ? "/earth-surface-640.webp" : "/earth-surface-1280.webp";
    void image.decode().then(() => { if (active) setTexture(image); }, () => { if (active) unavailable(); });
    return () => { active = false; };
  }, [unavailable]);
  useEffect(() => {
    const node = canvas.current;
    if (!node || !texture) return;
    let engine: ReturnType<typeof renderer>;
    try { engine = renderer(node, texture); } catch { unavailable(); return; }
    if (!engine) { unavailable(); return; }
    let visible = true;
    const refresh = () => { if (visible && !document.hidden) engine.draw(current.current * Math.PI / 180); };
    redraw.current = refresh;
    const intersection = new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; refresh(); });
    intersection.observe(node);
    const resize = new ResizeObserver(refresh);
    resize.observe(node);
    node.addEventListener("webglcontextlost", unavailable);
    document.addEventListener("visibilitychange", refresh);
    refresh();
    return () => {
      redraw.current = undefined;
      intersection.disconnect();
      resize.disconnect();
      node.removeEventListener("webglcontextlost", unavailable);
      document.removeEventListener("visibilitychange", refresh);
      engine.dispose();
    };
  }, [unavailable, texture]);
  useEffect(() => { current.current = angle; redraw.current?.(); }, [angle]);
  if (!texture) return <span className="earth-loading" role="status">Loading Earth imagery…</span>;
  return <div className="earth-interactive">
    <canvas ref={canvas} width="480" height="480" style={{ transform: `scale(${zoom})` }} aria-label="Rotatable Earth with NASA Blue Marble land and ocean imagery" role="img"
      onPointerDown={(event) => event.currentTarget.setPointerCapture(event.pointerId)}
      onPointerMove={(event) => {
        if (event.currentTarget.hasPointerCapture(event.pointerId)) {
          setAngle((previous) => ((previous + Math.round(event.movementX) + 540) % 360) - 180);
        }
      }} />
    <div className="earth-control">
      <label>Rotate globe <input type="range" min="-180" max="180" value={angle}
        aria-valuetext={`${angle} degrees`} onChange={(event) => setAngle(Number(event.target.value))} /></label>
      <div className="earth-zoom">
        <button disabled={zoom === 1} onClick={() => setZoom(1)}>Fit globe</button>
        <button disabled={zoom === 1.15} onClick={() => setZoom(1.15)}>Zoom in</button>
      </div>
    </div>
  </div>;
}

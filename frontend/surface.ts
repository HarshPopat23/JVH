import { W, H } from "./types";
export type Rectangle = {
  x: number;
  y: number;
  stroke: string;
  fill: string;
  stripe: string;
};
const vertex = `#version 300 es
in vec2 corner;
in vec2 position;
in vec3 border,inside,accent;
uniform vec2 viewport;
uniform vec2 size;
out vec2 local;
out vec3 edge,face,bar;
void main(){
 local=corner*size;
 edge=border;face=inside;bar=accent;
 gl_Position=vec4((position+local)/viewport*vec2(2.,-2.)+vec2(-1.,1.),0.,1.);
}`;
const fragment = `#version 300 es
precision highp float;
in vec2 local;
in vec3 edge,face,bar;
uniform vec2 size;
out vec4 color;
void main(){
 float radius=min(10.,size.y*.2);
 vec2 d=abs(local-size*.5)-size*.5+radius;
 float dist=length(max(d,0.))+min(max(d.x,d.y),0.)-radius;
 vec3 base=mix(face,edge,smoothstep(-1.65,-.6,dist));
 color=vec4(local.x<min(4.,size.x*.1)?bar:base,1.-smoothstep(-1.,0.,dist));
}`;

export function surface(
  canvas: HTMLCanvasElement,
  fallback: CanvasRenderingContext2D,
) {
  const gl = canvas.getContext("webgl2", {
    alpha: true,
    premultipliedAlpha: false,
  });
  if (!gl) {
    canvas.dataset.renderer = "canvas";
    return (rects: Rectangle[], zoom: number) => {
      for (const r of rects) {
        fallback.beginPath();
        fallback.roundRect(
          r.x,
          r.y,
          W * zoom,
          H * zoom,
          Math.min(10, H * zoom * 0.2),
        );
        fallback.fillStyle = r.fill;
        fallback.fill();
        fallback.strokeStyle = r.stroke;
        fallback.stroke();
        fallback.fillStyle = r.stripe;
        fallback.fillRect(r.x, r.y + 6 * zoom, 3, H * zoom - 12 * zoom);
      }
    };
  }
  canvas.dataset.renderer = "webgl2";
  const program = gl.createProgram()!;
  for (const [type, code] of [
    [gl.VERTEX_SHADER, vertex],
    [gl.FRAGMENT_SHADER, fragment],
  ] as const) {
    const shader = gl.createShader(type)!;
    gl.shaderSource(shader, code);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS))
      throw Error(gl.getShaderInfoLog(shader)!);
    gl.attachShader(program, shader);
  }
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS))
    throw Error(gl.getProgramInfoLog(program)!);
  gl.useProgram(program);
  const attribute = (
    name: string,
    count: number,
    stride: number,
    offset: number,
    divisor: number,
  ) => {
    const loc = gl.getAttribLocation(program, name);
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, count, gl.FLOAT, false, stride * 4, offset * 4);
    gl.vertexAttribDivisor(loc, divisor);
  };
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(
    gl.ARRAY_BUFFER,
    new Float32Array([0, 0, 1, 0, 0, 1, 1, 1]),
    gl.STATIC_DRAW,
  );
  attribute("corner", 2, 0, 0, 0);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  attribute("position", 2, 11, 0, 1);
  attribute("border", 3, 11, 2, 1);
  attribute("inside", 3, 11, 5, 1);
  attribute("accent", 3, 11, 8, 1);
  const colors = new Map<string, number[]>();
  function rgb(hex: string) {
    if (hex.length === 4) hex = hex.replace(/[^#]/g, (c) => c + c);
    if (!colors.has(hex))
      colors.set(
        hex,
        [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255),
      );
    return colors.get(hex)!;
  }
  const viewport = gl.getUniformLocation(program, "viewport"),
    size = gl.getUniformLocation(program, "size");
  return (rects: Rectangle[], zoom: number) => {
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.uniform2f(viewport, canvas.clientWidth, canvas.clientHeight);
    gl.uniform2f(size, W * zoom, H * zoom);
    const instances = new Float32Array(rects.length * 11);
    rects.forEach((r, i) =>
      instances.set(
        [r.x, r.y, ...rgb(r.stroke), ...rgb(r.fill), ...rgb(r.stripe)],
        11 * i,
      ),
    );
    gl.bufferData(gl.ARRAY_BUFFER, instances, gl.DYNAMIC_DRAW);
    gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, rects.length);
  };
}

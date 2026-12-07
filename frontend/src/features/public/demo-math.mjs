export const demoWidth = 720;
export const demoHeight = 420;

export function sampleWater(x, y) {
  const center = 0.51 + 0.18 * Math.sin(x * 7.8 + 0.3) + 0.045 * Math.sin(x * 19);
  const distance = Math.min(Math.abs(y - center), 0.6 * Math.hypot(x - 0.71, y - 0.69) + 0.018);
  return 1 / (1 + Math.exp((distance - 0.038) * 92));
}

export function noiseAt(x, y) {
  const value = Math.sin(x * 127.1 + y * 311.7) * 43758.5453;
  return value - Math.floor(value);
}

/**
 * The app icon as a PNG data URL, for Chrome notifications (SPEC §18.5.3).
 * `voxpop.svg` is drawn once onto a 128 px canvas and the result is cached.
 */

export const APP_ICON_SVG = '/voxpop.svg';
export const APP_ICON_SIZE = 128;

let cached: Promise<string> | undefined;

function draw(src: string, size: number): Promise<string> {
  return new Promise<string>((resolve, reject) => {
    const img = new Image();
    img.onload = () => {
      const canvas = document.createElement('canvas');
      canvas.width = size;
      canvas.height = size;
      const ctx = canvas.getContext('2d');
      if (!ctx) {
        reject(new Error('no 2d canvas context'));
        return;
      }
      ctx.drawImage(img, 0, 0, size, size);
      resolve(canvas.toDataURL('image/png'));
    };
    img.onerror = () => reject(new Error(`could not load ${src}`));
    img.src = src;
  });
}

/** PNG data URL of the mark at 128 px. A failed attempt is not cached, so a later call retries. */
export function appIconDataUrl(): Promise<string> {
  if (!cached) {
    cached = draw(APP_ICON_SVG, APP_ICON_SIZE).catch((err: unknown) => {
      cached = undefined;
      throw err;
    });
  }
  return cached;
}

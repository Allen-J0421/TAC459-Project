import { expect, it } from "vitest";
import QRCode from "qrcode";
import jsQR from "jsqr";
import { PNG } from "pngjs";
import { classroomQrOptions } from "./share";

it("decodes the classroom QR to the public HTTPS origin with a four-module quiet zone", async () => {
  const url = "https://tac459-project-production.up.railway.app";
  const png = PNG.sync.read(await QRCode.toBuffer(url, { ...classroomQrOptions, type: "png" }));
  const decoded = jsQR(new Uint8ClampedArray(png.data), png.width, png.height);
  expect(decoded?.data).toBe(url);
  expect(classroomQrOptions.margin).toBeGreaterThanOrEqual(4);
});

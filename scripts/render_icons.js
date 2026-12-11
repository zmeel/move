// Renders the PNG icons from move/web/static/icons/logo.svg, for browsers without SVG favicons
// (Safari), for the home screen of phones and for the web app manifest. Run from the repository root:
//   node scripts/render_icons.js        (needs Playwright with Chromium)
"use strict";

const path = require("path");
const { chromium } = require("playwright");

const ICON_DIR = path.join(__dirname, "..", "move", "web", "static", "icons");
const TILE_BACKGROUND = "#12141f"; // the dark tile of the logo, fills the corners on a phone
const ICONS = [
  { file: "favicon-32.png", size_px: 32, fillCorners: false },
  { file: "apple-touch-icon.png", size_px: 180, fillCorners: true }, // phones round it themselves
  { file: "icon-192.png", size_px: 192, fillCorners: true }, // the web app manifest (Android)
  { file: "icon-512.png", size_px: 512, fillCorners: true }, // the web app manifest, splash screen
];

async function renderIcon(browser, icon) {
  const viewport = { width: icon.size_px, height: icon.size_px };
  const page = await browser.newPage({ viewport, deviceScaleFactor: 1 });
  await page.goto(`file://${path.join(ICON_DIR, "logo.svg")}`);
  if (icon.fillCorners) {
    await page.evaluate((color) => (document.documentElement.style.background = color), TILE_BACKGROUND);
  }
  await page.screenshot({ path: path.join(ICON_DIR, icon.file), omitBackground: !icon.fillCorners });
  await page.close();
}

async function main() {
  const browser = await chromium.launch();
  for (const icon of ICONS) {
    await renderIcon(browser, icon);
  }
  await browser.close();
}

main();

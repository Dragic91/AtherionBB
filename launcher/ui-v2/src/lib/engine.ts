// The ONE place the UI binds to the launcher core.
//
// `./engine/impl` = the real engine facade (`$engine/facade`, launcher/engine-ts). Vite's
// `--mode mock` (npm run dev, npm run build:mock) aliases it to `./engine/mock.ts`, the in-browser
// mock with invented sample data for design review / screenshots. The app build is always real.
export * from "./engine/impl";

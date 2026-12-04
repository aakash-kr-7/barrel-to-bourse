/// <reference types="vite/client" />

// The build-time data bundle (vite.config.ts). Typed as unknown here and
// narrowed once in src/data/bundle.ts, the only module that imports it.
declare module "virtual:crn-data" {
  const bundle: unknown;
  export default bundle;
}

// TD-03: loaded with `node --import ./web/forwarded-for-preload.mjs web/server.js` (web/Dockerfile).
import { install } from "./forwarded-for.mjs";

install();

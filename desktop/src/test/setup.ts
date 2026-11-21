import { expect } from "vitest";
import * as matchers from "@testing-library/jest-dom/matchers";

const storage = new Map<string, string>();
const localStorageShim: Storage = {
  get length() {
    return storage.size;
  },
  clear: () => storage.clear(),
  getItem: (key) => storage.get(String(key)) ?? null,
  key: (index) => Array.from(storage.keys())[index] ?? null,
  removeItem: (key) => storage.delete(String(key)),
  setItem: (key, value) => storage.set(String(key), String(value)),
};

Object.defineProperty(window, "localStorage", {
  configurable: true,
  value: localStorageShim,
});
Object.defineProperty(globalThis, "localStorage", {
  configurable: true,
  value: localStorageShim,
});

expect.extend(matchers);

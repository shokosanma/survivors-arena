import { fetchJson } from '../engine/url.js'

/**
 * Shared JSON config loader for project config files.
 * Promises are cached so several nodes can request the same file concurrently.
 */
const cache = new Map()

export function loadJson(path) {
  if (!cache.has(path)) {
    cache.set(path, fetchJson(path).catch((err) => {
      console.error(`ConfigStore: failed to load ${path}`, err)
      throw err
    }))
  }
  return cache.get(path)
}

export function clearJsonCache() {
  cache.clear()
}
